"""Sales History views.

Stats, transactions and the receipt preview are SAMPLE DISPLAY DATA. The
backend will replace them with transaction queries and a receipt detail
lookup (see docs/BACKEND_INTEGRATION.md -> "Transaction history").
"""

from django.shortcuts import render

# ---------------------------------------------------------------------------
# SAMPLE DATA — remove when backend integration lands
# ---------------------------------------------------------------------------
SAMPLE_STATS = [
    {
        "label": "Today's Revenue",
        "value": "$1,284.50",
        "icon": "wallet",
        "tone": "brand",
        "trend": "+12.4%",
        "trend_direction": "up",
        "hint": "Compared with yesterday",
    },
    {
        "label": "Today's Transactions",
        "value": "86",
        "icon": "receipt-text",
        "tone": "sky",
        "trend": "+8.2%",
        "trend_direction": "up",
        "hint": "Completed and pending sales",
    },
    {
        "label": "Average Sale",
        "value": "$14.94",
        "icon": "bar-chart-3",
        "tone": "emerald",
        "trend": "+3.1%",
        "trend_direction": "up",
        "hint": "Revenue divided by transactions",
    },
    {
        "label": "Refunded",
        "value": "$74.00",
        "icon": "refresh-cw",
        "tone": "amber",
        "trend": "2 refunds",
        "trend_direction": "neutral",
        "hint": "Returned to customers today",
    },
]

SAMPLE_TRANSACTIONS = [
    {
        "receipt": "TX-2026-0086",
        "datetime": "Today, 10:42 AM",
        "customer": "Walk-in Customer",
        "items": "5 items",
        "payment": "Cash",
        "payment_icon": "banknote",
        "amount": "$83.48",
        "status_label": "Paid",
        "status_variant": "success",
    },
    {
        "receipt": "TX-2026-0085",
        "datetime": "Today, 10:18 AM",
        "customer": "Marco Reyes",
        "items": "1 item",
        "payment": "Cash",
        "payment_icon": "banknote",
        "amount": "$14.25",
        "status_label": "Paid",
        "status_variant": "success",
    },
    {
        "receipt": "TX-2026-0084",
        "datetime": "Today, 9:56 AM",
        "customer": "Walk-in Customer",
        "items": "5 items",
        "payment": "Card",
        "payment_icon": "credit-card",
        "amount": "$132.00",
        "status_label": "Paid",
        "status_variant": "success",
    },
    {
        "receipt": "TX-2026-0083",
        "datetime": "Today, 9:31 AM",
        "customer": "Ana Dela Cruz",
        "items": "2 items",
        "payment": "Mobile Transfer",
        "payment_icon": "wallet",
        "amount": "$48.00",
        "status_label": "Pending",
        "status_variant": "warning",
    },
    {
        "receipt": "TX-2026-0082",
        "datetime": "Today, 9:05 AM",
        "customer": "Walk-in Customer",
        "items": "1 item",
        "payment": "Cash",
        "payment_icon": "banknote",
        "amount": "$9.75",
        "status_label": "Refunded",
        "status_variant": "neutral",
    },
    {
        "receipt": "TX-2026-0081",
        "datetime": "Today, 8:47 AM",
        "customer": "Jose Santos",
        "items": "4 items",
        "payment": "Cash",
        "payment_icon": "banknote",
        "amount": "$67.50",
        "status_label": "Paid",
        "status_variant": "success",
    },
    {
        "receipt": "TX-2026-0080",
        "datetime": "Today, 8:30 AM",
        "customer": "Walk-in Customer",
        "items": "2 items",
        "payment": "Card",
        "payment_icon": "credit-card",
        "amount": "$37.00",
        "status_label": "Paid",
        "status_variant": "success",
    },
    {
        "receipt": "TX-2026-0079",
        "datetime": "Today, 8:12 AM",
        "customer": "Liza Cruz",
        "items": "3 items",
        "payment": "Cash",
        "payment_icon": "banknote",
        "amount": "$55.25",
        "status_label": "Paid",
        "status_variant": "success",
    },
]

PERIOD_FILTER_OPTIONS = [
    {"value": "today", "label": "Today"},
    {"value": "7d", "label": "Last 7 days"},
    {"value": "30d", "label": "Last 30 days"},
    {"value": "all", "label": "All time"},
]

STATUS_FILTER_OPTIONS = [
    {"value": "", "label": "All statuses"},
    {"value": "paid", "label": "Paid"},
    {"value": "pending", "label": "Pending"},
    {"value": "refunded", "label": "Refunded"},
]

SAMPLE_PAGINATION = {
    "summary": "Showing 1–8 of 86 transactions",
    "current": 1,
    "pages": [1, 2, 3, "ellipsis", 11],
    "previous_url": "",
    "next_url": "?page=2",
}

# Receipt preview modal (sample detail for TX-2026-0086).
SAMPLE_RECEIPT = {
    "number": "TX-2026-0086",
    "datetime": "Today, 10:42 AM",
    "cashier": "Shop Staff",
    "customer": "Walk-in Customer",
    "shop_name": "MotoShop Motorcycle Supply",
    "shop_address": "142 Rider's Avenue, Unit 4",
    "shop_phone": "(555) 014-2280",
    "items": [
        {"name": "Brake Pad Set – Front", "qty": 1, "unit_price": "$24.50", "line_total": "$24.50"},
        {"name": "Oil Filter – Universal", "qty": 1, "unit_price": "$8.50", "line_total": "$8.50"},
        {"name": "Engine Oil 10W-40 (1L)", "qty": 2, "unit_price": "$12.75", "line_total": "$25.50"},
        {"name": "Riding Gloves – Textile", "qty": 1, "unit_price": "$21.00", "line_total": "$21.00"},
    ],
    "subtotal": "$79.50",
    "discount": "$0.00",
    "tax": "$3.98",
    "total": "$83.48",
    "payment_method": "Cash",
    "amount_tendered": "$100.00",
    "change": "$16.52",
    "footer": "Thank you for your purchase. Ride safe!",
}


def index(request):
    """Sales history listing page (placeholder content only)."""
    filters = {
        "q": request.GET.get("q", ""),
        "period": request.GET.get("period", "today"),
        "status": request.GET.get("status", ""),
    }

    context = {
        "page_title": "Sales History",
        "page_subtitle": "Review completed transactions, payments and receipts.",
        "stats": SAMPLE_STATS,
        "transactions": SAMPLE_TRANSACTIONS,
        "filters": filters,
        "period_options": PERIOD_FILTER_OPTIONS,
        "status_options": STATUS_FILTER_OPTIONS,
        "pagination": SAMPLE_PAGINATION,
        "receipt": SAMPLE_RECEIPT,
    }
    return render(request, "sales/index.html", context)
