"""Dashboard views.

Everything in this module below ``index`` is SAMPLE DISPLAY DATA for the
frontend placeholder. When the backend is integrated, replace the sample
constants with real context built from models/services, keeping the same
structure (see docs/BACKEND_INTEGRATION.md -> "Dashboard statistics").
"""

from django.shortcuts import render

# ---------------------------------------------------------------------------
# SAMPLE DATA — remove when backend integration lands
# ---------------------------------------------------------------------------
SAMPLE_STATS = [
    {
        "label": "Today's Sales",
        "value": "$1,284.50",
        "icon": "wallet",
        "tone": "brand",
        "trend": "+12.4%",
        "trend_direction": "up",
        "hint": "Compared with yesterday",
    },
    {
        "label": "Total Products",
        "value": "248",
        "icon": "package",
        "tone": "sky",
        "trend": "6 new",
        "trend_direction": "neutral",
        "hint": "Across parts, accessories and oils",
    },
    {
        "label": "Low Stock Items",
        "value": "12",
        "icon": "triangle-alert",
        "tone": "amber",
        "trend": "Attention",
        "trend_direction": "warning",
        "hint": "At or below their reorder level",
    },
    {
        "label": "Total Transactions",
        "value": "86",
        "icon": "receipt-text",
        "tone": "emerald",
        "trend": "+8.2%",
        "trend_direction": "up",
        "hint": "Compared with yesterday",
    },
]

SAMPLE_SALES_CHART = {
    "period": "Last 7 days",
    "total": "$6,480.00",
    "change": "+9.8%",
    "change_note": "vs. previous 7 days",
    # height = bar height as a percentage of the chart area (0-100)
    "days": [
        {"label": "Mon", "amount": "$650", "height": 54, "peak": False},
        {"label": "Tue", "amount": "$790", "height": 66, "peak": False},
        {"label": "Wed", "amount": "$600", "height": 50, "peak": False},
        {"label": "Thu", "amount": "$980", "height": 82, "peak": False},
        {"label": "Fri", "amount": "$1,200", "height": 100, "peak": True},
        {"label": "Sat", "amount": "$1,150", "height": 96, "peak": False},
        {"label": "Sun", "amount": "$1,110", "height": 93, "peak": False},
    ],
}

SAMPLE_CATEGORIES = [
    {"name": "Motorcycle Parts", "products": "142 products", "share": "57%", "width": 57, "tone": "brand"},
    {"name": "Accessories", "products": "68 products", "share": "28%", "width": 28, "tone": "sky"},
    {"name": "Engine Oils", "products": "38 products", "share": "15%", "width": 15, "tone": "emerald"},
]

# Consumed by components/table.html (generic table). Cells with "badge" render
# components/status_badge.html; other cells render their "text" and "class".
SAMPLE_RECENT_TRANSACTIONS = {
    "columns": [
        {"label": "Receipt"},
        {"label": "Customer"},
        {"label": "Items", "align": "center"},
        {"label": "Amount", "align": "right"},
        {"label": "Status"},
        {"label": "Time", "align": "right"},
    ],
    "rows": [
        {
            "cells": [
                {"text": "TX-2026-0086", "class": "whitespace-nowrap font-mono text-xs font-semibold text-slate-900"},
                {"text": "Walk-in", "class": "whitespace-nowrap"},
                {"text": "5 items", "align": "center", "class": "whitespace-nowrap text-slate-500"},
                {"text": "$83.48", "align": "right", "class": "whitespace-nowrap font-semibold tabular-nums text-slate-900"},
                {"badge": "Paid", "badge_variant": "success", "badge_dot": True},
                {"text": "10:42 AM", "align": "right", "class": "whitespace-nowrap text-slate-500"},
            ]
        },
        {
            "cells": [
                {"text": "TX-2026-0085", "class": "whitespace-nowrap font-mono text-xs font-semibold text-slate-900"},
                {"text": "Marco Reyes"},
                {"text": "1 item", "align": "center", "class": "whitespace-nowrap text-slate-500"},
                {"text": "$14.25", "align": "right", "class": "whitespace-nowrap font-semibold tabular-nums text-slate-900"},
                {"badge": "Paid", "badge_variant": "success", "badge_dot": True},
                {"text": "10:18 AM", "align": "right", "class": "whitespace-nowrap text-slate-500"},
            ]
        },
        {
            "cells": [
                {"text": "TX-2026-0084", "class": "whitespace-nowrap font-mono text-xs font-semibold text-slate-900"},
                {"text": "Walk-in", "class": "whitespace-nowrap"},
                {"text": "5 items", "align": "center", "class": "whitespace-nowrap text-slate-500"},
                {"text": "$132.00", "align": "right", "class": "whitespace-nowrap font-semibold tabular-nums text-slate-900"},
                {"badge": "Paid", "badge_variant": "success", "badge_dot": True},
                {"text": "9:56 AM", "align": "right", "class": "whitespace-nowrap text-slate-500"},
            ]
        },
        {
            "cells": [
                {"text": "TX-2026-0083", "class": "whitespace-nowrap font-mono text-xs font-semibold text-slate-900"},
                {"text": "Ana Dela Cruz"},
                {"text": "2 items", "align": "center", "class": "whitespace-nowrap text-slate-500"},
                {"text": "$48.00", "align": "right", "class": "whitespace-nowrap font-semibold tabular-nums text-slate-900"},
                {"badge": "Pending", "badge_variant": "warning", "badge_dot": True},
                {"text": "9:31 AM", "align": "right", "class": "whitespace-nowrap text-slate-500"},
            ]
        },
        {
            "cells": [
                {"text": "TX-2026-0082", "class": "whitespace-nowrap font-mono text-xs font-semibold text-slate-900"},
                {"text": "Walk-in", "class": "whitespace-nowrap"},
                {"text": "1 item", "align": "center", "class": "whitespace-nowrap text-slate-500"},
                {"text": "$9.75", "align": "right", "class": "whitespace-nowrap font-semibold tabular-nums text-slate-900"},
                {"badge": "Refunded", "badge_variant": "neutral", "badge_dot": True},
                {"text": "9:05 AM", "align": "right", "class": "whitespace-nowrap text-slate-500"},
            ]
        },
    ],
    "empty_message": "No transactions recorded yet today.",
}

SAMPLE_LOW_STOCK_ITEMS = [
    {
        "name": "Oil Filter – Universal",
        "sku": "FLT-3002",
        "icon": "settings",
        "tone": "rose",
        "stock": "0 left",
        "status_label": "Out of Stock",
        "status_variant": "danger",
    },
    {
        "name": "Engine Oil 10W-40 (1L)",
        "sku": "OIL-2004",
        "icon": "droplet",
        "tone": "amber",
        "stock": "2 left",
        "status_label": "Low Stock",
        "status_variant": "warning",
    },
    {
        "name": "Brake Pad Set – Front",
        "sku": "BRK-1001",
        "icon": "wrench",
        "tone": "amber",
        "stock": "3 left",
        "status_label": "Low Stock",
        "status_variant": "warning",
    },
    {
        "name": "Clutch Cable – Heavy Duty",
        "sku": "CLT-2310",
        "icon": "layers",
        "tone": "amber",
        "stock": "4 left",
        "status_label": "Low Stock",
        "status_variant": "warning",
    },
    {
        "name": "Iridium Spark Plug",
        "sku": "SPK-5003",
        "icon": "box",
        "tone": "amber",
        "stock": "5 left",
        "status_label": "Low Stock",
        "status_variant": "warning",
    },
]


def index(request):
    """Dashboard overview page. Replace SAMPLE_* context with backend data."""
    context = {
        "page_title": "Dashboard",
        "page_subtitle": "Overview of today's shop activity.",
        "stats": SAMPLE_STATS,
        "sales_chart": SAMPLE_SALES_CHART,
        "categories": SAMPLE_CATEGORIES,
        "recent_transactions": SAMPLE_RECENT_TRANSACTIONS,
        "low_stock_items": SAMPLE_LOW_STOCK_ITEMS,
    }
    return render(request, "dashboard/index.html", context)
