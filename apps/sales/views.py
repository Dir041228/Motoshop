"""Sales History views: filtered list, receipt pages and CSV export."""

import csv
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.db.models import Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone

from apps.core.formatting import format_money, quantize_money
from apps.core.pagination import build_pagination, paginate
from apps.shop_settings.models import ShopSettings

from .models import Transaction
from .receipts import (
    PERIOD_FILTER_OPTIONS,
    STATUS_FILTER_OPTIONS,
    build_receipt_context,
    customer_display,
    format_datetime,
    payment_display,
    status_display,
)


def _day_start(day):
    return timezone.make_aware(datetime.combine(day, time.min))


def _parse_filters(request):
    q = (request.GET.get("q") or "").strip()
    period = (request.GET.get("period") or "today").strip()
    if period not in {option["value"] for option in PERIOD_FILTER_OPTIONS}:
        period = "today"
    status = (request.GET.get("status") or "").strip()
    if status not in {"paid", "pending", "refunded"}:
        status = ""
    return q, period, status


def _filtered_transactions(q, period, status):
    queryset = Transaction.objects.prefetch_related("items").select_related("cashier")
    today = timezone.localdate()
    if period == "today":
        queryset = queryset.filter(created_at__gte=_day_start(today))
    elif period == "7d":
        queryset = queryset.filter(created_at__gte=_day_start(today - timedelta(days=6)))
    elif period == "30d":
        queryset = queryset.filter(created_at__gte=_day_start(today - timedelta(days=29)))
    if status:
        queryset = queryset.filter(status=status)
    if q:
        queryset = queryset.filter(
            Q(receipt_number__icontains=q) | Q(customer_name__icontains=q)
        )
    return queryset.order_by("-created_at", "-id")


def _today_stats(currency):
    today = timezone.localdate()
    start = _day_start(today)
    end = _day_start(today + timedelta(days=1))
    todays = Transaction.objects.filter(created_at__gte=start, created_at__lt=end)
    paid_total = (
        todays.filter(status=Transaction.Status.PAID).aggregate(total=Sum("total"))[
            "total"
        ]
        or Decimal("0.00")
    )
    transaction_count = todays.count()
    average = (
        quantize_money(paid_total / transaction_count)
        if transaction_count
        else Decimal("0.00")
    )
    refunded = todays.filter(status=Transaction.Status.REFUNDED)
    refunded_total = refunded.aggregate(total=Sum("total"))["total"] or Decimal("0.00")
    refunded_count = refunded.count()

    return [
        {
            "label": "Today's Revenue",
            "value": format_money(paid_total, currency),
            "icon": "wallet",
            "tone": "brand",
            "hint": "Paid sales made today",
        },
        {
            "label": "Today's Transactions",
            "value": str(transaction_count),
            "icon": "receipt-text",
            "tone": "sky",
            "hint": "Completed and pending sales",
        },
        {
            "label": "Average Sale",
            "value": format_money(average, currency),
            "icon": "bar-chart-3",
            "tone": "emerald",
            "hint": "Revenue divided by transactions",
        },
        {
            "label": "Refunded",
            "value": format_money(refunded_total, currency),
            "icon": "refresh-cw",
            "tone": "amber",
            "trend": f"{refunded_count} refund{'s' if refunded_count != 1 else ''}"
            if refunded_count
            else "",
            "trend_direction": "neutral",
            "hint": "Returned to customers today",
        },
    ]


def _transaction_row(transaction, settings_row):
    currency = settings_row.currency
    payment_label, payment_icon = payment_display(transaction)
    status_label, status_variant = status_display(transaction)
    quantity = sum(item.quantity for item in transaction.items.all())
    return {
        "id": transaction.pk,
        "modal_id": f"receipt-modal-{transaction.pk}",
        "receipt_url": reverse("sales:receipt", args=[transaction.pk]),
        "receipt": transaction.receipt_number,
        "datetime": format_datetime(transaction.created_at),
        "customer": customer_display(transaction),
        "items": f"{quantity} item" if quantity == 1 else f"{quantity} items",
        "payment": payment_label,
        "payment_icon": payment_icon,
        "amount": format_money(transaction.total, currency),
        "status_label": status_label,
        "status_variant": status_variant,
        "receipt_context": build_receipt_context(transaction, settings_row),
    }


def index(request):
    settings_row = ShopSettings.load()
    currency = settings_row.currency
    q, period, status = _parse_filters(request)

    queryset = _filtered_transactions(q, period, status)
    page_obj = paginate(queryset, request.GET.get("page"), settings_row.page_size)
    pagination = build_pagination(page_obj, request.GET, "transactions")
    transactions = [
        _transaction_row(tx, settings_row) for tx in page_obj.object_list
    ]

    context = {
        "page_title": "Sales History",
        "page_subtitle": "Review completed transactions, payments and receipts.",
        "stats": _today_stats(currency),
        "transactions": transactions,
        "filters": {"q": q, "period": period, "status": status},
        "period_options": PERIOD_FILTER_OPTIONS,
        "status_options": STATUS_FILTER_OPTIONS,
        "pagination": pagination,
        "export_query": f"q={q}&period={period}&status={status}",
    }
    return render(request, "sales/index.html", context)


def receipt(request, pk):
    settings_row = ShopSettings.load()
    transaction = get_object_or_404(
        Transaction.objects.prefetch_related("items").select_related("cashier"), pk=pk
    )
    context = {
        "page_title": f"Receipt {transaction.receipt_number}",
        "page_subtitle": "Receipt preview and print.",
        "transaction": transaction,
        "receipt": build_receipt_context(transaction, settings_row),
    }
    return render(request, "sales/receipt.html", context)


def export(request):
    settings_row = ShopSettings.load()
    currency = settings_row.currency
    q, period, status = _parse_filters(request)
    queryset = _filtered_transactions(q, period, status)

    today = timezone.localdate()
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = (
        f'attachment; filename="sales-{today.isoformat()}.csv"'
    )
    writer = csv.writer(response)
    writer.writerow(
        ["Receipt", "Date & Time", "Customer", "Items", "Payment", "Amount", "Status"]
    )
    for transaction in queryset:
        payment_label, _ = payment_display(transaction)
        status_label, _ = status_display(transaction)
        quantity = sum(item.quantity for item in transaction.items.all())
        writer.writerow(
            [
                transaction.receipt_number,
                timezone.localtime(transaction.created_at).isoformat(timespec="seconds"),
                customer_display(transaction),
                quantity,
                payment_label,
                format_money(transaction.total, currency),
                status_label,
            ]
        )
    return response
