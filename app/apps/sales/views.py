"""Sales History views: filtered list, receipt pages, CSV and PDF export."""

import csv
import io
import logging
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q, Sum
from django.http import FileResponse, HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from apps.core.formatting import format_money, quantize_money
from apps.core.pagination import build_pagination, paginate
from apps.core.roles import cashier_required
from apps.core.version import APP_VERSION
from apps.reports import pdf as pdf_reports
from apps.shop_settings.models import ShopSettings

from .models import Transaction
from .services import RefundError, refund_transaction
from .receipts import (
    PERIOD_FILTER_OPTIONS,
    STATUS_FILTER_OPTIONS,
    build_receipt_context,
    customer_display,
    format_datetime,
    payment_display,
    status_display,
)


logger = logging.getLogger(__name__)

SALES_PDF_REPORT_TYPE = "Sales-History"
SALES_PDF_TITLE = "Sales History Report"


def _day_start(day):
    return timezone.make_aware(datetime.combine(day, time.min))


def _parse_filters(request, default_period="today"):
    q = (request.GET.get("q") or "").strip()
    period = (request.GET.get("period") or default_period).strip()
    if period not in {option["value"] for option in PERIOD_FILTER_OPTIONS}:
        period = default_period
    status = (request.GET.get("status") or "").strip()
    if status not in {"paid", "pending", "refunded"}:
        status = ""
    return q, period, status


def _filtered_transactions(q, period, status):
    queryset = Transaction.objects.prefetch_related("items").select_related(
        "cashier", "refunded_by"
    )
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
    refunded_by = ""
    if transaction.refunded_by:
        refunded_by = (
            transaction.refunded_by.get_full_name()
            or transaction.refunded_by.get_username()
        )
    return {
        "id": transaction.pk,
        "modal_id": f"receipt-modal-{transaction.pk}",
        "refund_modal_id": f"refund-modal-{transaction.pk}",
        "refund_form_id": f"refund-form-{transaction.pk}",
        "refund_reason_id": f"refund-reason-{transaction.pk}",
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
        "status": transaction.status,
        "is_refunded": transaction.status == Transaction.Status.REFUNDED,
        "refundable": transaction.status == Transaction.Status.PAID,
        "refund_reason": transaction.refund_reason,
        "refunded_at": (
            format_datetime(transaction.refunded_at)
            if transaction.refunded_at
            else ""
        ),
        "refunded_by": refunded_by,
        "receipt_context": build_receipt_context(transaction, settings_row),
    }


@login_required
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


def _refund_stats(currency):
    today = timezone.localdate()
    start = _day_start(today)
    end = _day_start(today + timedelta(days=1))
    refunded = Transaction.objects.filter(status=Transaction.Status.REFUNDED)
    today_refunds = refunded.filter(refunded_at__gte=start, refunded_at__lt=end)
    today_total = today_refunds.aggregate(total=Sum("total"))["total"] or Decimal("0.00")
    today_count = today_refunds.count()
    all_total = refunded.aggregate(total=Sum("total"))["total"] or Decimal("0.00")
    all_count = refunded.count()
    return [
        {
            "label": "Refunded Today",
            "value": format_money(today_total, currency),
            "icon": "refresh-cw",
            "tone": "rose",
            "hint": "Amount returned to customers today",
        },
        {
            "label": "Refunds Today",
            "value": str(today_count),
            "icon": "receipt-text",
            "tone": "amber",
            "hint": "Refunds recorded today",
        },
        {
            "label": "Total Refunded",
            "value": format_money(all_total, currency),
            "icon": "wallet",
            "tone": "brand",
            "hint": "All refunded transactions on record",
        },
        {
            "label": "Total Refunds",
            "value": str(all_count),
            "icon": "layers",
            "tone": "sky",
            "hint": "Refunded transactions on record",
        },
    ]


@cashier_required
def refunds(request):
    """Cashier refund desk: find a sale, record the refund reason and review refunds."""
    settings_row = ShopSettings.load()
    currency = settings_row.currency
    q, period, status = _parse_filters(request, default_period="all")

    queryset = _filtered_transactions(q, period, status)
    page_obj = paginate(queryset, request.GET.get("page"), settings_row.page_size)
    pagination = build_pagination(page_obj, request.GET, "transactions")
    transactions = [
        _transaction_row(tx, settings_row) for tx in page_obj.object_list
    ]
    status_options = [
        {"value": "", "label": "All statuses"},
        {"value": "paid", "label": "Paid (refundable)"},
        {"value": "refunded", "label": "Refunded"},
    ]

    context = {
        "page_title": "Refunds",
        "page_subtitle": "Refund a customer's purchase and record the reason for the owner's records.",
        "stats": _refund_stats(currency),
        "transactions": transactions,
        "filters": {"q": q, "period": period, "status": status},
        "period_options": PERIOD_FILTER_OPTIONS,
        "status_options": status_options,
        "pagination": pagination,
    }
    return render(request, "sales/refunds.html", context)


@cashier_required
@require_POST
def refund(request, pk):
    """Record a refund with a required reason, then return to the refunds list."""
    try:
        sale = refund_transaction(
            transaction_id=pk,
            reason=request.POST.get("reason", ""),
            user=request.user,
        )
    except RefundError as error:
        messages.error(request, str(error))
    else:
        messages.success(
            request,
            f"Refund recorded for {sale.receipt_number}. "
            f"Reason: {sale.refund_reason}",
        )
    return HttpResponseRedirect(reverse("sales:refunds"))


@login_required
def receipt(request, pk):
    settings_row = ShopSettings.load()
    transaction = get_object_or_404(
        Transaction.objects.prefetch_related("items").select_related(
            "cashier", "refunded_by"
        ),
        pk=pk,
    )
    context = {
        "page_title": f"Receipt {transaction.receipt_number}",
        "page_subtitle": "Receipt preview and print.",
        "transaction": transaction,
        "receipt": build_receipt_context(transaction, settings_row),
    }
    return render(request, "sales/receipt.html", context)


@login_required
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
        [
            "Receipt",
            "Date & Time",
            "Customer",
            "Items",
            "Payment",
            "Amount",
            "Status",
            "Refund Reason",
            "Refunded At",
            "Refunded By",
        ]
    )
    for transaction in queryset:
        payment_label, _ = payment_display(transaction)
        status_label, _ = status_display(transaction)
        quantity = sum(item.quantity for item in transaction.items.all())
        refunded_by = ""
        if transaction.refunded_by:
            refunded_by = (
                transaction.refunded_by.get_full_name()
                or transaction.refunded_by.get_username()
            )
        writer.writerow(
            [
                transaction.receipt_number,
                timezone.localtime(transaction.created_at).isoformat(timespec="seconds"),
                customer_display(transaction),
                quantity,
                payment_label,
                format_money(transaction.total, currency),
                status_label,
                transaction.refund_reason,
                (
                    timezone.localtime(transaction.refunded_at).isoformat(
                        timespec="seconds"
                    )
                    if transaction.refunded_at
                    else ""
                ),
                refunded_by,
            ]
        )
    return response


@login_required
@require_GET
def pdf_download(request):
    """Return the filtered sales history as a locally generated PDF."""
    try:
        settings_row = ShopSettings.load()
        currency = settings_row.currency
        q, period, status = _parse_filters(request)
        transactions = list(_filtered_transactions(q, period, status))
        generated_at = timezone.localtime()

        period_label = next(
            option["label"] for option in PERIOD_FILTER_OPTIONS if option["value"] == period
        )
        status_label = next(
            option["label"] for option in STATUS_FILTER_OPTIONS if option["value"] == status
        )

        rows = []
        paid_total = Decimal("0.00")
        refunded_total = Decimal("0.00")
        paid_count = 0
        for tx in transactions:
            payment_label, _ = payment_display(tx)
            tx_status_label, tx_status_variant = status_display(tx)
            quantity = sum(item.quantity for item in tx.items.all())
            if tx.status == Transaction.Status.PAID:
                paid_total += tx.total
                paid_count += 1
            elif tx.status == Transaction.Status.REFUNDED:
                refunded_total += tx.total
            rows.append(
                {
                    "receipt": tx.receipt_number,
                    "datetime": format_datetime(tx.created_at),
                    "customer": customer_display(tx),
                    "items": f"{quantity} item" if quantity == 1 else f"{quantity} items",
                    "payment": payment_label,
                    "amount": format_money(tx.total, currency),
                    "status_label": tx_status_label,
                    "status_variant": tx_status_variant,
                    "refund_reason": tx.refund_reason,
                }
            )

        average = quantize_money(paid_total / paid_count) if paid_count else Decimal("0.00")
        active_filters = [
            f"Period: {period_label}",
            f"Status: {status_label}",
            f"Search: {q}" if q else "Search: none",
        ]
        context = {
            "APP_VERSION": APP_VERSION,
            "shop_name": settings_row.name,
            "shop_address": settings_row.address,
            "shop_phone": settings_row.phone,
            "report_title": SALES_PDF_TITLE,
            "report_type": SALES_PDF_REPORT_TYPE,
            "generated_at_display": generated_at.strftime("%Y-%m-%d %H:%M"),
            "period_name": period_label,
            "status_name": status_label,
            "search_text": q,
            "active_filters_text": " · ".join(active_filters),
            "stats": [
                {
                    "label": "Transactions",
                    "value": str(len(rows)),
                    "hint": "Matching the selected filters",
                },
                {
                    "label": "Paid Sales",
                    "value": format_money(paid_total, currency),
                    "hint": "Sum of paid transactions",
                },
                {
                    "label": "Refunded",
                    "value": format_money(refunded_total, currency),
                    "hint": "Sum of refunded transactions",
                },
                {
                    "label": "Average Paid Sale",
                    "value": format_money(average, currency),
                    "hint": "Paid sales divided by paid transactions",
                },
            ],
            "transactions": rows,
            **{
                f"font_{key}_uri": value
                for key, value in pdf_reports.font_paths().items()
            },
        }

        filename = pdf_reports.build_filename(
            SALES_PDF_REPORT_TYPE,
            generated_at.date(),
        )
        pdf_bytes = pdf_reports.render_pdf(context, template_name="sales/pdf.html")
        if not pdf_bytes.startswith(b"%PDF-"):
            raise ValueError("PDF renderer returned an invalid PDF document.")

        response = FileResponse(
            io.BytesIO(pdf_bytes),
            content_type="application/pdf",
            as_attachment=True,
            filename=filename,
        )
        response["Cache-Control"] = "no-store"
        response["X-Content-Type-Options"] = "nosniff"
        return response

    except Exception:
        logger.exception("Sales History PDF generation failed")
        return HttpResponse(
            "The PDF could not be generated. "
            "Please try again, or contact your supplier if the problem continues.",
            status=500,
            content_type="text/plain; charset=utf-8",
        )
