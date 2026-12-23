"""Reports views: real sales and inventory aggregations for the selected period."""

import csv
import io
import logging
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.db.models import F, Sum
from django.http import FileResponse, HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET

from apps.core.formatting import format_money, quantize_money
from apps.core.roles import admin_required
from apps.core.version import APP_VERSION
from apps.inventory.models import Category, Product
from apps.sales.models import Transaction, TransactionItem
from apps.shop_settings.models import ShopSettings

from . import pdf as pdf_reports

logger = logging.getLogger(__name__)

PERIOD_OPTIONS = [
    {"value": "week", "label": "This week"},
    {"value": "month", "label": "This month"},
    {"value": "quarter", "label": "This quarter"},
    {"value": "year", "label": "This year"},
]

TONE_CYCLE = ["brand", "sky", "emerald"]
PERIOD_VALUES = {option["value"] for option in PERIOD_OPTIONS}
REPORT_TITLE = "Sales & Inventory Report"


def _clean_period(value: str | None) -> str:
    """Only accept known period filters; anything else uses the default."""
    period = (value or "month").strip()
    return period if period in PERIOD_VALUES else "month"


def _date_range_label(start: date, end_exclusive: date) -> str:
    last_day = end_exclusive - timedelta(days=1)
    return (
        f"{start:%b} {start.day}, {start.year} – "
        f"{last_day:%b} {last_day.day}, {last_day.year}"
    )


def _day_start(day: date):
    return timezone.make_aware(datetime.combine(day, time.min))


def _bounds(period: str, today: date):
    """Return (start_date, end_date_exclusive, prev_start, prev_end, label)."""
    if period == "week":
        start = today - timedelta(days=today.weekday())
        end = start + timedelta(days=7)
        prev_start = start - timedelta(days=7)
        prev_end = start
        last_day = end - timedelta(days=1)
        label = f"{start:%b} {start.day} – {last_day:%b} {last_day.day}, {last_day.year}"
    elif period == "month":
        start = today.replace(day=1)
        end = (
            start.replace(year=start.year + 1, month=1)
            if start.month == 12
            else start.replace(month=start.month + 1)
        )
        prev_end = start
        prev_start = (start - timedelta(days=1)).replace(day=1)
        label = f"{start:%B %Y}"
    elif period == "quarter":
        quarter = (today.month - 1) // 3
        start_month = quarter * 3 + 1
        start = date(today.year, start_month, 1)
        end = date(
            today.year + (1 if start_month + 3 > 12 else 0),
            ((start_month + 2) % 12) + 1,
            1,
        )
        prev_end = start
        prev_start = date(
            start.year - (1 if start_month == 1 else 0),
            12 if start_month == 1 else start_month - 3,
            1,
        )
        label = f"Q{quarter + 1} {today.year}"
    else:
        start = date(today.year, 1, 1)
        end = date(today.year + 1, 1, 1)
        prev_start = date(today.year - 1, 1, 1)
        prev_end = start
        label = str(today.year)
    return start, end, prev_start, prev_end, label


def _paid_transactions(start: date, end: date):
    return Transaction.objects.filter(
        status=Transaction.Status.PAID,
        created_at__gte=_day_start(start),
        created_at__lt=_day_start(end),
    )


def _summary(start: date, end: date):
    transactions = _paid_transactions(start, end)
    gross = transactions.aggregate(total=Sum("total"))["total"] or Decimal("0.00")
    count = transactions.count()
    items = (
        TransactionItem.objects.filter(transaction__in=transactions).aggregate(
            total=Sum("quantity")
        )["total"]
        or 0
    )
    average = quantize_money(gross / count) if count else Decimal("0.00")
    return {"gross": gross, "count": count, "items": items, "average": average}


def _trend(current, previous):
    if previous and previous > 0:
        change = (Decimal(current) - Decimal(previous)) / Decimal(previous) * Decimal("100")
        sign = "+" if change >= 0 else ""
        direction = "up" if change >= 0 else "down"
        return f"{sign}{change:.1f}%", direction
    return "", ""


def _buckets(period: str, start: date, end: date, paid):
    """Return a list of (label, amount) buckets for the chart."""
    amounts = {}

    def add(index, amount):
        amounts[index] = amounts.get(index, Decimal("0.00")) + amount

    if period == "week":
        labels = [f"{d:%a}" for d in [start + timedelta(days=i) for i in range(7)]]
        for tx in paid:
            local_day = timezone.localtime(tx.created_at).date()
            index = (local_day - start).days
            if 0 <= index < 7:
                add(index, tx.total)
        return [(labels[i], amounts.get(i, Decimal("0.00"))) for i in range(7)]

    if period == "month":
        days_in_month = (end - timedelta(days=1)).day
        bucket_count = (days_in_month + 6) // 7
        for tx in paid:
            local_day = timezone.localtime(tx.created_at).date()
            index = (local_day.day - 1) // 7
            if 0 <= index < bucket_count:
                add(index, tx.total)
        return [
            (f"Week {i + 1}", amounts.get(i, Decimal("0.00")))
            for i in range(bucket_count)
        ]

    if period == "quarter":
        for tx in paid:
            local_day = timezone.localtime(tx.created_at).date()
            index = (local_day.month - start.month) % 12
            if 0 <= index < 3:
                add(index, tx.total)
        return [
            (f"{date(start.year, start.month + i, 1):%b}", amounts.get(i, Decimal("0.00")))
            for i in range(3)
        ]

    for tx in paid:
        local_day = timezone.localtime(tx.created_at).date()
        index = local_day.month - 1
        add(index, tx.total)
    return [
        (f"{date(start.year, i + 1, 1):%b}", amounts.get(i, Decimal("0.00")))
        for i in range(12)
    ]


def _compact_money(amount, currency: str) -> str:
    amount = quantize_money(amount)
    if amount == amount.to_integral_value():
        return f"{currency}{int(amount):,}"
    return format_money(amount, currency)


def _revenue_chart(period, start, end, paid, currency):
    buckets = _buckets(period, start, end, paid)
    max_amount = max((amount for _, amount in buckets), default=Decimal("0.00"))
    bars = []
    for label, amount in buckets:
        height = int((amount / max_amount * 100).to_integral_value()) if max_amount > 0 else 0
        bars.append(
            {
                "label": label,
                "amount": _compact_money(amount, currency),
                "height": height,
                "peak": max_amount > 0 and amount == max_amount,
            }
        )
    total = sum((amount for _, amount in buckets), Decimal("0.00"))
    average = total / len(buckets) if buckets else Decimal("0.00")
    best = max_amount
    subtitles = {
        "week": "Daily gross sales for this week",
        "month": "Weekly gross sales for this month",
        "quarter": "Monthly gross sales for this quarter",
        "year": "Monthly gross sales for this year",
    }
    return {
        "title": "Revenue Trend",
        "subtitle": subtitles.get(period, "Gross sales for the selected period"),
        "total": format_money(total, currency),
        "average": format_money(average, currency),
        "best": format_money(best, currency),
        "bars": bars,
    }


def _category_sales(paid, currency):
    rows = (
        TransactionItem.objects.filter(transaction__in=paid)
        .values("product__category_id", "product__category__name", "product__category__description")
        .annotate(revenue=Sum("line_total"))
    )
    revenue_by_category = {}
    names = {}
    notes = {}
    for row in rows:
        cid = row["product__category_id"]
        revenue_by_category[cid] = row["revenue"] or Decimal("0.00")
        names[cid] = row["product__category__name"]
        notes[cid] = row["product__category__description"] or ""

    categories = list(Category.objects.filter(is_active=True).order_by("name"))
    for category in categories:
        names.setdefault(category.pk, category.name)
        notes.setdefault(category.pk, category.description or "")
        revenue_by_category.setdefault(category.pk, Decimal("0.00"))

    total_revenue = sum(revenue_by_category.values(), Decimal("0.00"))
    result = []
    for index, (cid, revenue) in enumerate(sorted(revenue_by_category.items(), key=lambda item: (-item[1], names[item[0]]))):
        width = int((revenue / total_revenue * 100).to_integral_value()) if total_revenue > 0 else 0
        result.append(
            {
                "name": names[cid],
                "note": notes.get(cid, ""),
                "amount": format_money(revenue, currency),
                "share": f"{width}%",
                "width": width,
                "tone": TONE_CYCLE[index % len(TONE_CYCLE)],
            }
        )
    return result


def _top_products(paid, currency):
    rows = (
        TransactionItem.objects.filter(transaction__in=paid)
        .values("product_id", "product__name", "product__category__name")
        .annotate(units=Sum("quantity"), revenue=Sum("line_total"))
        .order_by("-revenue", "-units")[:5]
    )
    table_rows = []
    for index, row in enumerate(rows, start=1):
        table_rows.append(
            {
                "cells": [
                    {"text": f"{index:02d}", "class": "font-mono text-xs text-slate-400"},
                    {"text": row["product__name"], "class": "font-semibold text-slate-900"},
                    {"text": row["product__category__name"] or "—"},
                    {"text": str(row["units"] or 0), "align": "right", "class": "tabular-nums"},
                    {
                        "text": format_money(row["revenue"] or Decimal("0.00"), currency),
                        "align": "right",
                        "class": "font-semibold tabular-nums text-slate-900",
                    },
                ]
            }
        )
    return {
        "columns": [
            {"label": "#"},
            {"label": "Product"},
            {"label": "Category"},
            {"label": "Units", "align": "right"},
            {"label": "Revenue", "align": "right"},
        ],
        "rows": table_rows,
        "empty_message": "No products sold in this period.",
    }


def _low_stock_items():
    products = (
        Product.objects.filter(is_active=True, stock_quantity__lte=F("reorder_level"))
        .order_by("stock_quantity", "reorder_level", "name")[:10]
    )
    items = []
    for product in products:
        label, variant = (
            ("Out of Stock", "danger")
            if product.stock_quantity <= 0
            else ("Low Stock", "warning")
        )
        items.append(
            {
                "name": product.name,
                "sku": product.sku,
                "stock_text": f"{product.stock_quantity} left · reorder at {product.reorder_level}",
                "status_label": label,
                "status_variant": variant,
            }
        )
    return items


def _build_report(period: str, settings_row):
    currency = settings_row.currency
    today = timezone.localdate()
    start, end, prev_start, prev_end, period_label = _bounds(period, today)

    current = _summary(start, end)
    previous = _summary(prev_start, prev_end)

    gross_trend, gross_dir = _trend(current["gross"], previous["gross"])
    count_trend, count_dir = _trend(current["count"], previous["count"])
    avg_trend, avg_dir = _trend(current["average"], previous["average"])
    items_trend, items_dir = _trend(current["items"], previous["items"])

    hint = "Compared with previous period"
    stats = [
        {
            "label": "Gross Sales",
            "value": format_money(current["gross"], currency),
            "icon": "wallet",
            "tone": "brand",
            "trend": gross_trend,
            "trend_direction": gross_dir,
            "hint": hint if gross_trend else "",
        },
        {
            "label": "Transactions",
            "value": str(current["count"]),
            "icon": "receipt-text",
            "tone": "sky",
            "trend": count_trend,
            "trend_direction": count_dir,
            "hint": hint if count_trend else "",
        },
        {
            "label": "Average Sale",
            "value": format_money(current["average"], currency),
            "icon": "bar-chart-3",
            "tone": "emerald",
            "trend": avg_trend,
            "trend_direction": avg_dir,
            "hint": hint if avg_trend else "",
        },
        {
            "label": "Items Sold",
            "value": f"{current['items']:,}",
            "icon": "package",
            "tone": "amber",
            "trend": items_trend,
            "trend_direction": items_dir,
            "hint": hint if items_trend else "",
        },
    ]

    paid = list(_paid_transactions(start, end))
    chart = _revenue_chart(period, start, end, paid, currency)
    category_sales = _category_sales(paid, currency)
    top_products = _top_products(paid, currency)
    low_stock = _low_stock_items()

    period_name = next(
        option["label"] for option in PERIOD_OPTIONS if option["value"] == period
    )

    return {
        "period": period,
        "period_options": PERIOD_OPTIONS,
        "period_label": period_label,
        "period_name": period_name,
        "date_range_label": _date_range_label(start, end),
        "stats": stats,
        "revenue_chart": chart,
        "category_sales": category_sales,
        "top_products": top_products,
        "low_stock_items": low_stock,
        "summary": current,
    }


@admin_required
def index(request):
    period = _clean_period(request.GET.get("period"))
    settings_row = ShopSettings.load()
    report = _build_report(period, settings_row)
    context = {
        "page_title": "Reports",
        "page_subtitle": "Sales performance and inventory insights at a glance.",
        **report,
    }
    return render(request, "reports/index.html", context)


@admin_required
@require_GET
def pdf_download(request):
    """Return the selected report as a locally generated PDF download."""
    try:
        period = _clean_period(request.GET.get("period"))
        settings_row = ShopSettings.load()
        report = _build_report(period, settings_row)
        generated_at = timezone.localtime()

        context = {
            **report,
            "APP_VERSION": APP_VERSION,
            "shop_name": settings_row.name,
            "shop_address": settings_row.address,
            "shop_phone": settings_row.phone,
            "report_title": REPORT_TITLE,
            "report_type": pdf_reports.REPORT_TYPE,
            "generated_at_display": generated_at.strftime("%Y-%m-%d %H:%M"),
            "active_filters_text": (
                f"Period: {report['period_name']} (no other filters)"
            ),
            **{
                f"font_{key}_uri": value
                for key, value in pdf_reports.font_paths().items()
            },
        }

        filename = pdf_reports.build_filename(
            pdf_reports.REPORT_TYPE,
            generated_at.date(),
        )
        pdf_bytes = pdf_reports.render_pdf(context)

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
        logger.exception(
            "PDF report generation failed (period=%s)",
            request.GET.get("period", "month"),
        )
        return HttpResponse(
            "The PDF report could not be generated. "
            "Please try again, or contact your supplier if the problem continues.",
            status=500,
            content_type="text/plain; charset=utf-8",
        )


@admin_required
def export(request):
    period = _clean_period(request.GET.get("period"))
    settings_row = ShopSettings.load()
    currency = settings_row.currency
    report = _build_report(period, settings_row)
    today = timezone.localdate()

    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = (
        f'attachment; filename="reports-{period}-{today.isoformat()}.csv"'
    )
    writer = csv.writer(response)
    writer.writerow(["MotoShop Report", report["period_label"]])
    writer.writerow([])
    writer.writerow(["Summary"])
    writer.writerow(["Metric", "Value"])
    for stat in report["stats"]:
        writer.writerow([stat["label"], stat["value"]])
    writer.writerow([])
    writer.writerow(["Revenue Trend"])
    writer.writerow(["Bucket", "Amount"])
    for bar in report["revenue_chart"]["bars"]:
        writer.writerow([bar["label"], bar["amount"]])
    writer.writerow([])
    writer.writerow(["Sales by Category"])
    writer.writerow(["Category", "Amount", "Share"])
    for category in report["category_sales"]:
        writer.writerow([category["name"], category["amount"], category["share"]])
    writer.writerow([])
    writer.writerow(["Top Selling Products"])
    writer.writerow(["Rank", "Product", "Category", "Units", "Revenue"])
    for row in report["top_products"]["rows"]:
        cells = row["cells"]
        writer.writerow([cell.get("text", "") for cell in cells])
    writer.writerow([])
    writer.writerow(["Low Stock Items"])
    writer.writerow(["Product", "SKU", "Stock", "Status"])
    for item in report["low_stock_items"]:
        writer.writerow([item["name"], item["sku"], item["stock_text"], item["status_label"]])
    return response
