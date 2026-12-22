"""Reports views.

All figures and chart series are SAMPLE DISPLAY DATA. Report aggregation and
CSV/print export are backend responsibilities (see docs/BACKEND_INTEGRATION.md
-> "Reports").
"""

from django.shortcuts import render

# ---------------------------------------------------------------------------
# SAMPLE DATA — remove when backend integration lands
# ---------------------------------------------------------------------------
PERIOD_OPTIONS = [
    {"value": "week", "label": "This week"},
    {"value": "month", "label": "This month"},
    {"value": "quarter", "label": "This quarter"},
    {"value": "year", "label": "This year"},
]

SAMPLE_STATS = [
    {
        "label": "Gross Sales",
        "value": "$12,480.00",
        "icon": "wallet",
        "tone": "brand",
        "trend": "+9.8%",
        "trend_direction": "up",
        "hint": "Compared with previous month",
    },
    {
        "label": "Transactions",
        "value": "412",
        "icon": "receipt-text",
        "tone": "sky",
        "trend": "+4.1%",
        "trend_direction": "up",
        "hint": "Compared with previous month",
    },
    {
        "label": "Average Sale",
        "value": "$30.29",
        "icon": "bar-chart-3",
        "tone": "emerald",
        "trend": "+5.5%",
        "trend_direction": "up",
        "hint": "Gross sales divided by transactions",
    },
    {
        "label": "Items Sold",
        "value": "1,286",
        "icon": "package",
        "tone": "amber",
        "trend": "+6.2%",
        "trend_direction": "up",
        "hint": "Total units across all categories",
    },
]

SAMPLE_REVENUE_CHART = {
    "title": "Revenue Trend",
    "subtitle": "Weekly gross sales for the selected period",
    "total": "$12,480.00",
    "average": "$2,496.00",
    "best": "$3,650.00",
    # height = bar height as a percentage of the chart area (0-100)
    "bars": [
        {"label": "Week 1", "amount": "$1,820", "height": 50, "peak": False},
        {"label": "Week 2", "amount": "$2,240", "height": 61, "peak": False},
        {"label": "Week 3", "amount": "$1,980", "height": 54, "peak": False},
        {"label": "Week 4", "amount": "$2,790", "height": 76, "peak": False},
        {"label": "Week 5", "amount": "$3,650", "height": 100, "peak": True},
    ],
}

SAMPLE_CATEGORY_SALES = [
    {
        "name": "Motorcycle Parts",
        "note": "Brake pads, filters, chains and consumables",
        "amount": "$6,240.00",
        "share": "50%",
        "width": 50,
        "tone": "brand",
    },
    {
        "name": "Accessories",
        "note": "Helmets, gloves and riding gear",
        "amount": "$3,868.80",
        "share": "31%",
        "width": 31,
        "tone": "sky",
    },
    {
        "name": "Engine Oils",
        "note": "Lubricants and fluids",
        "amount": "$2,371.20",
        "share": "19%",
        "width": 19,
        "tone": "emerald",
    },
]

# Consumed by components/table.html (generic table).
SAMPLE_TOP_PRODUCTS = {
    "columns": [
        {"label": "#"},
        {"label": "Product"},
        {"label": "Category"},
        {"label": "Units", "align": "right"},
        {"label": "Revenue", "align": "right"},
    ],
    "rows": [
        {
            "cells": [
                {"text": "01", "class": "font-mono text-xs text-slate-400"},
                {"text": "Engine Oil 10W-40 (1L)", "class": "font-semibold text-slate-900"},
                {"text": "Engine Oils"},
                {"text": "148", "align": "right", "class": "tabular-nums"},
                {"text": "$1,887.00", "align": "right", "class": "font-semibold tabular-nums text-slate-900"},
            ]
        },
        {
            "cells": [
                {"text": "02", "class": "font-mono text-xs text-slate-400"},
                {"text": "Brake Pad Set – Front", "class": "font-semibold text-slate-900"},
                {"text": "Parts"},
                {"text": "96", "align": "right", "class": "tabular-nums"},
                {"text": "$2,352.00", "align": "right", "class": "font-semibold tabular-nums text-slate-900"},
            ]
        },
        {
            "cells": [
                {"text": "03", "class": "font-mono text-xs text-slate-400"},
                {"text": "Riding Gloves – Textile", "class": "font-semibold text-slate-900"},
                {"text": "Accessories"},
                {"text": "74", "align": "right", "class": "tabular-nums"},
                {"text": "$1,554.00", "align": "right", "class": "font-semibold tabular-nums text-slate-900"},
            ]
        },
        {
            "cells": [
                {"text": "04", "class": "font-mono text-xs text-slate-400"},
                {"text": "Oil Filter – Universal", "class": "font-semibold text-slate-900"},
                {"text": "Parts"},
                {"text": "132", "align": "right", "class": "tabular-nums"},
                {"text": "$1,122.00", "align": "right", "class": "font-semibold tabular-nums text-slate-900"},
            ]
        },
        {
            "cells": [
                {"text": "05", "class": "font-mono text-xs text-slate-400"},
                {"text": "Iridium Spark Plug", "class": "font-semibold text-slate-900"},
                {"text": "Parts"},
                {"text": "88", "align": "right", "class": "tabular-nums"},
                {"text": "$858.00", "align": "right", "class": "font-semibold tabular-nums text-slate-900"},
            ]
        },
    ],
    "empty_message": "No products sold in this period.",
}

SAMPLE_LOW_STOCK_ITEMS = [
    {
        "name": "Oil Filter – Universal",
        "sku": "FLT-3002",
        "stock_text": "0 left · reorder at 10",
        "status_label": "Out of Stock",
        "status_variant": "danger",
    },
    {
        "name": "Engine Oil 10W-40 (1L)",
        "sku": "OIL-2004",
        "stock_text": "2 left · reorder at 12",
        "status_label": "Low Stock",
        "status_variant": "warning",
    },
    {
        "name": "Brake Pad Set – Front",
        "sku": "BRK-1001",
        "stock_text": "3 left · reorder at 8",
        "status_label": "Low Stock",
        "status_variant": "warning",
    },
    {
        "name": "Clutch Cable – Heavy Duty",
        "sku": "CLT-2310",
        "stock_text": "4 left · reorder at 8",
        "status_label": "Low Stock",
        "status_variant": "warning",
    },
    {
        "name": "Iridium Spark Plug",
        "sku": "SPK-5003",
        "stock_text": "5 left · reorder at 10",
        "status_label": "Low Stock",
        "status_variant": "warning",
    },
]


def index(request):
    """Reports page (placeholder content only)."""
    period = request.GET.get("period", "month")
    if period not in {option["value"] for option in PERIOD_OPTIONS}:
        period = "month"

    context = {
        "page_title": "Reports",
        "page_subtitle": "Sales performance and inventory insights at a glance.",
        "period": period,
        "period_options": PERIOD_OPTIONS,
        "period_label": "December 2026",
        "stats": SAMPLE_STATS,
        "revenue_chart": SAMPLE_REVENUE_CHART,
        "category_sales": SAMPLE_CATEGORY_SALES,
        "top_products": SAMPLE_TOP_PRODUCTS,
        "low_stock_items": SAMPLE_LOW_STOCK_ITEMS,
    }
    return render(request, "reports/index.html", context)
