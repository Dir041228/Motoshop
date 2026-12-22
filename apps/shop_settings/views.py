"""Shop Settings views.

The shop profile below is SAMPLE DISPLAY DATA. The backend will replace it
with a ShopSettings model (singleton row) and handle saving the form and
database backups (see docs/BACKEND_INTEGRATION.md -> "Shop settings").
"""

from django.shortcuts import render

# ---------------------------------------------------------------------------
# SAMPLE DATA — remove when backend integration lands
# ---------------------------------------------------------------------------
SAMPLE_SHOP = {
    "name": "MotoShop Motorcycle Supply",
    "phone": "(555) 014-2280",
    "email": "hello@motoshop.local",
    "address": "142 Rider's Avenue, Unit 4\nSpringfield",
    "currency": "$",
    "receipt_footer": "Thank you for your purchase. Ride safe!",
    "low_stock_threshold": 5,
    "page_size": "10",
}

PAGE_SIZE_OPTIONS = [
    {"value": "10", "label": "10 rows per page"},
    {"value": "25", "label": "25 rows per page"},
    {"value": "50", "label": "50 rows per page"},
]

SAMPLE_STORAGE = {
    "database_path": "database/db.sqlite3",
    "mode": "SQLite · single computer",
    "last_backup": "No backup taken yet",
    "app_version": "0.1.0",
}


def index(request):
    """Settings page (placeholder content only)."""
    context = {
        "page_title": "Settings",
        "page_subtitle": "Shop profile, inventory preferences and local data.",
        "shop": SAMPLE_SHOP,
        "page_size_options": PAGE_SIZE_OPTIONS,
        "storage": SAMPLE_STORAGE,
    }
    return render(request, "shop_settings/index.html", context)
