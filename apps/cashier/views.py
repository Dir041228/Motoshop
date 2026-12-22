"""Cashier / POS views.

Product cards and the cart are SAMPLE DISPLAY DATA. No cart logic, totals
calculation, stock deduction or payment handling happens here yet. The
backend will own cart state (session), price/total calculation and checkout
(see docs/BACKEND_INTEGRATION.md -> "Cart management" and "Checkout").
"""

from django.shortcuts import render

# ---------------------------------------------------------------------------
# SAMPLE DATA — remove when backend integration lands
# ---------------------------------------------------------------------------
CATEGORIES = [
    {"key": "all", "label": "All products"},
    {"key": "parts", "label": "Parts"},
    {"key": "accessories", "label": "Accessories"},
    {"key": "oils", "label": "Engine Oils"},
]

SAMPLE_PRODUCTS = [
    {
        "name": "Brake Pad Set – Front",
        "sku": "BRK-1001",
        "category": "Parts",
        "category_key": "parts",
        "icon": "wrench",
        "price": "$24.50",
        "stock_text": "3 in stock",
        "stock_state": "low",
        "available": True,
    },
    {
        "name": "Oil Filter – Universal",
        "sku": "FLT-3002",
        "category": "Parts",
        "category_key": "parts",
        "icon": "settings",
        "price": "$8.50",
        "stock_text": "Out of stock",
        "stock_state": "out",
        "available": False,
    },
    {
        "name": "Engine Oil 10W-40 (1L)",
        "sku": "OIL-2004",
        "category": "Engine Oils",
        "category_key": "oils",
        "icon": "droplet",
        "price": "$12.75",
        "stock_text": "24 in stock",
        "stock_state": "ok",
        "available": True,
    },
    {
        "name": "Full-Face Helmet – Matte Black",
        "sku": "ACC-1105",
        "category": "Accessories",
        "category_key": "accessories",
        "icon": "tag",
        "price": "$79.00",
        "stock_text": "14 in stock",
        "stock_state": "ok",
        "available": True,
    },
    {
        "name": "Drive Chain 428H-120L",
        "sku": "CHN-4007",
        "category": "Parts",
        "category_key": "parts",
        "icon": "layers",
        "price": "$18.25",
        "stock_text": "22 in stock",
        "stock_state": "ok",
        "available": True,
    },
    {
        "name": "Riding Gloves – Textile",
        "sku": "ACC-1120",
        "category": "Accessories",
        "category_key": "accessories",
        "icon": "tag",
        "price": "$21.00",
        "stock_text": "18 in stock",
        "stock_state": "ok",
        "available": True,
    },
]

SAMPLE_CART = {
    "items": [
        {
            "name": "Engine Oil 10W-40 (1L)",
            "sku": "OIL-2004",
            "category": "Engine Oils",
            "category_key": "oils",
            "icon": "droplet",
            "unit_price": "$12.75",
            "quantity": 4,
            "line_total": "$51.00",
        },
        {
            "name": "Brake Pad Set – Front",
            "sku": "BRK-1001",
            "category": "Parts",
            "category_key": "parts",
            "icon": "wrench",
            "unit_price": "$24.50",
            "quantity": 1,
            "line_total": "$24.50",
        },
        {
            "name": "Full-Face Helmet – Matte Black",
            "sku": "ACC-1105",
            "category": "Accessories",
            "category_key": "accessories",
            "icon": "tag",
            "unit_price": "$79.00",
            "quantity": 1,
            "line_total": "$79.00",
        },
    ],
    "item_count": 6,
    "subtotal": "$154.50",
    "discount": "-$5.00",
    "tax": "$7.48",
    "total": "$156.98",
}

PAYMENT_METHOD_OPTIONS = [
    {"value": "cash", "label": "Cash"},
    {"value": "card", "label": "Card"},
    {"value": "transfer", "label": "Mobile / Bank Transfer"},
]


def index(request):
    """Cashier / POS page (placeholder content only)."""
    context = {
        "page_title": "Cashier / POS",
        "page_subtitle": "Select products, build the cart and complete the sale.",
        # Search form state (GET ?q=...). Backend will run the real search.
        "search_query": request.GET.get("q", ""),
        "categories": CATEGORIES,
        "products": SAMPLE_PRODUCTS,
        "cart": SAMPLE_CART,
        "payment_method_options": PAYMENT_METHOD_OPTIONS,
    }
    return render(request, "cashier/index.html", context)
