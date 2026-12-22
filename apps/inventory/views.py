"""Inventory views.

The listing and modal option lists below are SAMPLE DISPLAY DATA. No models,
queries, filtering or writes happen yet. When the backend is integrated it
should read GET filters (q, category, status, page), query products, and pass
the same context keys (see docs/BACKEND_INTEGRATION.md -> "Inventory").
"""

from django.shortcuts import render

# ---------------------------------------------------------------------------
# SAMPLE DATA — remove when backend integration lands
# ---------------------------------------------------------------------------
SAMPLE_STATS = [
    {
        "label": "Total Products",
        "value": "248",
        "icon": "package",
        "tone": "sky",
        "trend": "3 categories",
        "trend_direction": "neutral",
        "hint": "Parts, accessories and engine oils",
    },
    {
        "label": "Stock Value",
        "value": "$18,420.00",
        "icon": "wallet",
        "tone": "brand",
        "trend": "At selling price",
        "trend_direction": "neutral",
        "hint": "Estimated value of items on hand",
    },
    {
        "label": "Low Stock Items",
        "value": "12",
        "icon": "triangle-alert",
        "tone": "amber",
        "trend": "Reorder soon",
        "trend_direction": "warning",
        "hint": "At or below their reorder level",
    },
    {
        "label": "Out of Stock",
        "value": "3",
        "icon": "circle-alert",
        "tone": "rose",
        "trend": "Unavailable",
        "trend_direction": "neutral",
        "hint": "Cannot be sold in the cashier",
    },
]

SAMPLE_PRODUCTS = [
    {
        "name": "Brake Pad Set – Front",
        "sku": "BRK-1001",
        "category": "Parts",
        "category_key": "parts",
        "icon": "wrench",
        "price": "$24.50",
        "stock": 3,
        "unit": "pcs",
        "reorder_level": 8,
        "status_label": "Low Stock",
        "status_variant": "warning",
    },
    {
        "name": "Engine Oil 10W-40 (1L)",
        "sku": "OIL-2004",
        "category": "Engine Oils",
        "category_key": "oils",
        "icon": "droplet",
        "price": "$12.75",
        "stock": 2,
        "unit": "bottles",
        "reorder_level": 12,
        "status_label": "Low Stock",
        "status_variant": "warning",
    },
    {
        "name": "Oil Filter – Universal",
        "sku": "FLT-3002",
        "category": "Parts",
        "category_key": "parts",
        "icon": "settings",
        "price": "$8.50",
        "stock": 0,
        "unit": "pcs",
        "reorder_level": 10,
        "status_label": "Out of Stock",
        "status_variant": "danger",
    },
    {
        "name": "Full-Face Helmet – Matte Black",
        "sku": "ACC-1105",
        "category": "Accessories",
        "category_key": "accessories",
        "icon": "tag",
        "price": "$79.00",
        "stock": 14,
        "unit": "pcs",
        "reorder_level": 5,
        "status_label": "In Stock",
        "status_variant": "success",
    },
    {
        "name": "Drive Chain 428H-120L",
        "sku": "CHN-4007",
        "category": "Parts",
        "category_key": "parts",
        "icon": "layers",
        "price": "$18.25",
        "stock": 22,
        "unit": "pcs",
        "reorder_level": 6,
        "status_label": "In Stock",
        "status_variant": "success",
    },
    {
        "name": "Engine Oil 20W-50 (1L)",
        "sku": "OIL-2011",
        "category": "Engine Oils",
        "category_key": "oils",
        "icon": "droplet",
        "price": "$13.50",
        "stock": 36,
        "unit": "bottles",
        "reorder_level": 12,
        "status_label": "In Stock",
        "status_variant": "success",
    },
    {
        "name": "Iridium Spark Plug",
        "sku": "SPK-5003",
        "category": "Parts",
        "category_key": "parts",
        "icon": "box",
        "price": "$9.75",
        "stock": 5,
        "unit": "pcs",
        "reorder_level": 10,
        "status_label": "Low Stock",
        "status_variant": "warning",
    },
    {
        "name": "Riding Gloves – Textile",
        "sku": "ACC-1120",
        "category": "Accessories",
        "category_key": "accessories",
        "icon": "tag",
        "price": "$21.00",
        "stock": 18,
        "unit": "pairs",
        "reorder_level": 6,
        "status_label": "In Stock",
        "status_variant": "success",
    },
]

# Option lists are passed from the view so templates never hard-code choices
# and the backend can supply ModelChoiceField / TextChoices values later.
CATEGORY_FILTER_OPTIONS = [
    {"value": "", "label": "All categories"},
    {"value": "parts", "label": "Parts"},
    {"value": "accessories", "label": "Accessories"},
    {"value": "oils", "label": "Engine Oils"},
]

PRODUCT_CATEGORY_OPTIONS = [
    {"value": "", "label": "Select category"},
    {"value": "parts", "label": "Parts"},
    {"value": "accessories", "label": "Accessories"},
    {"value": "oils", "label": "Engine Oils"},
]

STOCK_STATUS_OPTIONS = [
    {"value": "", "label": "All stock levels"},
    {"value": "in_stock", "label": "In stock"},
    {"value": "low_stock", "label": "Low stock"},
    {"value": "out_of_stock", "label": "Out of stock"},
]

UNIT_OPTIONS = [
    {"value": "pcs", "label": "Pieces (pcs)"},
    {"value": "bottles", "label": "Bottles"},
    {"value": "pairs", "label": "Pairs"},
    {"value": "sets", "label": "Sets"},
    {"value": "liters", "label": "Liters"},
]

ADJUSTMENT_TYPE_OPTIONS = [
    {"value": "in", "label": "Stock in — received or added"},
    {"value": "out", "label": "Stock out — damaged, returned or correction"},
]

# Product choices for the "Adjust Stock" modal select.
STOCK_PRODUCT_OPTIONS = [{"value": "", "label": "Select a product"}]
for _product in SAMPLE_PRODUCTS:
    STOCK_PRODUCT_OPTIONS.append(
        {"value": _product["sku"], "label": f"{_product['name']} · {_product['sku']}"}
    )

SAMPLE_PAGINATION = {
    "summary": "Showing 1–8 of 248 products",
    "current": 1,
    "pages": [1, 2, 3, "ellipsis", 31],
    "previous_url": "",
    "next_url": "?page=2",
}


def index(request):
    """Inventory listing page (placeholder content only)."""
    # Keep the filter controls in sync with the query string on reload.
    # The backend will use exactly these GET parameters to filter the queryset.
    filters = {
        "q": request.GET.get("q", ""),
        "category": request.GET.get("category", ""),
        "status": request.GET.get("status", ""),
    }

    context = {
        "page_title": "Inventory",
        "page_subtitle": "Manage motorcycle parts, accessories and engine oils.",
        "stats": SAMPLE_STATS,
        "products": SAMPLE_PRODUCTS,
        "filters": filters,
        "category_filter_options": CATEGORY_FILTER_OPTIONS,
        "stock_status_options": STOCK_STATUS_OPTIONS,
        # Modal form choices
        "product_category_options": PRODUCT_CATEGORY_OPTIONS,
        "unit_options": UNIT_OPTIONS,
        "adjustment_type_options": ADJUSTMENT_TYPE_OPTIONS,
        "stock_product_options": STOCK_PRODUCT_OPTIONS,
        "pagination": SAMPLE_PAGINATION,
    }
    return render(request, "inventory/index.html", context)
