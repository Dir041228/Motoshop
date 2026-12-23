"""Dashboard views: today's figures, sales chart, categories and low-stock alerts."""

from datetime import datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth.decorators import login_required
from django.db.models import Count, F, Q, Sum
from django.shortcuts import render
from django.utils import timezone

from apps.core.formatting import format_money, quantize_money
from apps.inventory.models import Category, Product
from apps.inventory.services import product_display_icon
from apps.sales.models import Transaction
from apps.sales.receipts import (
    customer_display,
    format_clock,
    payment_display,
    status_display,
)
from apps.shop_settings.models import ShopSettings

TONE_CYCLE = ["brand", "sky", "emerald"]


def _day_start(day):
    return timezone.make_aware(datetime.combine(day, time.min))


def _paid_sum(day) -> Decimal:
    return (
        Transaction.objects.filter(
            status=Transaction.Status.PAID,
            created_at__gte=_day_start(day),
            created_at__lt=_day_start(day + timedelta(days=1)),
        ).aggregate(total=Sum("total"))["total"]
        or Decimal("0.00")
    )


def _trend(current, previous):
    if previous and previous > 0:
        change = (Decimal(current) - Decimal(previous)) / Decimal(previous) * Decimal("100")
        sign = "+" if change >= 0 else ""
        direction = "up" if change >= 0 else "down"
        return f"{sign}{change:.1f}%", direction
    return "", ""


def _stats(currency, active_products):
    today = timezone.localdate()
    yesterday = today - timedelta(days=1)

    today_sales = _paid_sum(today)
    yesterday_sales = _paid_sum(yesterday)
    sales_trend, sales_dir = _trend(today_sales, yesterday_sales)

    today_count = Transaction.objects.filter(
        created_at__gte=_day_start(today), created_at__lt=_day_start(today + timedelta(days=1))
    ).count()
    yesterday_count = Transaction.objects.filter(
        created_at__gte=_day_start(yesterday),
        created_at__lt=_day_start(today),
    ).count()
    count_trend, count_dir = _trend(today_count, yesterday_count)

    total_products = active_products.count()
    week_start = today - timedelta(days=today.weekday())
    new_this_week = active_products.filter(
        created_at__gte=_day_start(week_start)
    ).count()
    low_stock = active_products.filter(stock_quantity__lte=F("reorder_level")).count()

    return [
        {
            "label": "Today's Sales",
            "value": format_money(today_sales, currency),
            "icon": "wallet",
            "tone": "brand",
            "trend": sales_trend,
            "trend_direction": sales_dir,
            "hint": "Compared with yesterday" if sales_trend else "Today's paid sales",
        },
        {
            "label": "Total Products",
            "value": str(total_products),
            "icon": "package",
            "tone": "sky",
            "trend": f"{new_this_week} new" if new_this_week else "",
            "trend_direction": "neutral",
            "hint": "Across parts, accessories and oils",
        },
        {
            "label": "Low Stock Items",
            "value": str(low_stock),
            "icon": "triangle-alert",
            "tone": "amber",
            "trend": "Attention" if low_stock else "",
            "trend_direction": "warning",
            "hint": "At or below their reorder level",
        },
        {
            "label": "Total Transactions",
            "value": str(today_count),
            "icon": "receipt-text",
            "tone": "emerald",
            "trend": count_trend,
            "trend_direction": count_dir,
            "hint": "Compared with yesterday" if count_trend else "Transactions today",
        },
    ]


def _sales_chart(currency):
    today = timezone.localdate()
    days = []
    total = Decimal("0.00")
    for offset in range(6, -1, -1):
        day = today - timedelta(days=offset)
        amount = _paid_sum(day)
        total += amount
        days.append({"date": day, "label": f"{day:%a}", "amount": amount})

    previous_total = sum(
        (_paid_sum(today - timedelta(days=offset)) for offset in range(13, 6)),
        Decimal("0.00"),
    )
    change, _ = _trend(total, previous_total)

    max_amount = max((item["amount"] for item in days), default=Decimal("0.00"))
    result_days = []
    for item in days:
        amount = item["amount"]
        height = int((amount / max_amount * 100).to_integral_value()) if max_amount > 0 else 0
        if amount == amount.to_integral_value():
            amount_label = f"{currency}{int(amount):,}"
        else:
            amount_label = format_money(amount, currency)
        result_days.append(
            {
                "label": item["label"],
                "amount": amount_label,
                "height": height,
                "peak": max_amount > 0 and amount == max_amount,
            }
        )

    return {
        "period": "Last 7 days",
        "total": format_money(total, currency),
        "change": change,
        "change_note": "vs. previous 7 days" if change else "Previous 7 days: no sales to compare",
        "days": result_days,
    }


def _categories(active_products):
    total = active_products.count()
    rows = (
        active_products.values("category__id", "category__name")
        .annotate(count=Count("id"))
        .order_by("-count", "category__name")
    )
    result = []
    for index, row in enumerate(rows):
        count = row["count"]
        width = int(Decimal(count) / Decimal(total) * 100) if total else 0
        result.append(
            {
                "name": row["category__name"],
                "products": f"{count} product" if count == 1 else f"{count} products",
                "share": f"{width}%",
                "width": width,
                "tone": TONE_CYCLE[index % len(TONE_CYCLE)],
            }
        )
    if not result:
        # Still show the active categories with zero counts.
        for index, category in enumerate(Category.objects.filter(is_active=True).order_by("name")):
            result.append(
                {
                    "name": category.name,
                    "products": "0 products",
                    "share": "0%",
                    "width": 0,
                    "tone": TONE_CYCLE[index % len(TONE_CYCLE)],
                }
            )
    return result


def _recent_transactions(currency):
    today = timezone.localdate()
    todays = Transaction.objects.filter(
        created_at__gte=_day_start(today), created_at__lt=_day_start(today + timedelta(days=1))
    ).prefetch_related("items")
    transactions = list(todays.order_by("-created_at", "-id")[:5])
    if not transactions:
        transactions = list(
            Transaction.objects.prefetch_related("items").order_by("-created_at", "-id")[:5]
        )

    rows = []
    for tx in transactions:
        quantity = sum(item.quantity for item in tx.items.all())
        _, payment_icon = payment_display(tx)
        status_label, status_variant = status_display(tx)
        rows.append(
            {
                "cells": [
                    {
                        "text": tx.receipt_number,
                        "class": "whitespace-nowrap font-mono text-xs font-semibold text-slate-900",
                    },
                    {"text": customer_display(tx, walk_in="Walk-in"), "class": "whitespace-nowrap"},
                    {
                        "text": f"{quantity} item" if quantity == 1 else f"{quantity} items",
                        "align": "center",
                        "class": "whitespace-nowrap text-slate-500",
                    },
                    {
                        "text": format_money(tx.total, currency),
                        "align": "right",
                        "class": "whitespace-nowrap font-semibold tabular-nums text-slate-900",
                    },
                    {"badge": status_label, "badge_variant": status_variant, "badge_dot": True},
                    {
                        "text": format_clock(tx.created_at),
                        "align": "right",
                        "class": "whitespace-nowrap text-slate-500",
                    },
                ]
            }
        )
    return {
        "columns": [
            {"label": "Receipt"},
            {"label": "Customer"},
            {"label": "Items", "align": "center"},
            {"label": "Amount", "align": "right"},
            {"label": "Status"},
            {"label": "Time", "align": "right"},
        ],
        "rows": rows,
        "empty_message": "No transactions recorded yet today.",
    }


def _low_stock_items():
    products = list(
        Product.objects.filter(is_active=True, stock_quantity__lte=F("reorder_level"))
        .select_related("category")
        .order_by("stock_quantity", "reorder_level", "name")[:5]
    )
    items = []
    for product in products:
        out = product.stock_quantity <= 0
        items.append(
            {
                "name": product.name,
                "sku": product.sku,
                "icon": product_display_icon(product),
                "tone": "rose" if out else "amber",
                "stock": f"{product.stock_quantity} left",
                "status_label": "Out of Stock" if out else "Low Stock",
                "status_variant": "danger" if out else "warning",
            }
        )
    return items


@login_required
def index(request):
    settings_row = ShopSettings.load()
    currency = settings_row.currency
    active_products = Product.objects.filter(is_active=True)
    context = {
        "page_title": "Dashboard",
        "page_subtitle": "Overview of today's shop activity.",
        "stats": _stats(currency, active_products),
        "sales_chart": _sales_chart(currency),
        "categories": _categories(active_products),
        "recent_transactions": _recent_transactions(currency),
        "low_stock_items": _low_stock_items(),
        "total_products": active_products.count(),
        "low_stock_count": active_products.filter(stock_quantity__lte=F("reorder_level")).count(),
    }
    return render(request, "dashboard/index.html", context)
