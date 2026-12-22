"""Shop Settings views: view/save shop profile and back up the SQLite file."""

import sqlite3

from django.conf import settings as django_settings
from django.contrib import messages
from django.db import connection
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.core.version import APP_VERSION

from .forms import ShopSettingsForm
from .models import ShopSettings

BACKUP_DIR = django_settings.BASE_DIR / "database" / "backups"


def _shop_dict(row):
    return {
        "name": row.name,
        "phone": row.phone,
        "email": row.email,
        "address": row.address,
        "currency": row.currency,
        "receipt_footer": row.receipt_footer,
        "low_stock_threshold": row.low_stock_threshold,
        "page_size": str(row.page_size),
    }


def _storage(row):
    last_backup = "Never"
    if row.last_backup_at:
        last_backup = timezone.localtime(row.last_backup_at).strftime("%b %d, %Y · %I:%M %p").replace(" 0", " ")
    return {
        "database_path": "database/db.sqlite3",
        "mode": "SQLite · single computer",
        "last_backup": last_backup,
        "app_version": APP_VERSION,
    }


def _context(row, form=None):
    return {
        "page_title": "Settings",
        "page_subtitle": "Shop profile, inventory preferences and local data.",
        "shop": _shop_dict(row),
        "form": form if form is not None else ShopSettingsForm(instance=row),
        "page_size_options": [
            {"value": "10", "label": "10 rows per page"},
            {"value": "25", "label": "25 rows per page"},
            {"value": "50", "label": "50 rows per page"},
        ],
        "storage": _storage(row),
    }


def index(request):
    row = ShopSettings.load()
    return render(request, "shop_settings/index.html", _context(row))


@require_POST
def save(request):
    row = ShopSettings.load()
    form = ShopSettingsForm(request.POST, instance=row)
    if form.is_valid():
        form.save()
        messages.success(request, "Settings saved.")
        return redirect("settings:index")
    messages.error(request, "Please fix the errors below.")
    return render(request, "shop_settings/index.html", _context(row, form=form))


@require_POST
def backup(request):
    row = ShopSettings.load()
    try:
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        stamp = timezone.localtime().strftime("%Y%m%d-%H%M%S")
        target = BACKUP_DIR / f"motoshop-{stamp}.sqlite3"
        connection.ensure_connection()
        source = connection.connection
        destination = sqlite3.connect(str(target))
        try:
            source.backup(destination)
            destination.commit()
        finally:
            destination.close()
        row.last_backup_at = timezone.now()
        row.save(update_fields=["last_backup_at", "updated_at"])
        messages.success(
            request, f"Database backed up to database/backups/{target.name}."
        )
    except Exception:
        messages.error(request, "The database backup could not be created.")
    return redirect(reverse("settings:index"))
