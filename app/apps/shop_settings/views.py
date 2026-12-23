"""Shop Settings views: view/save shop profile and back up the SQLite file."""

import logging
from pathlib import Path

from django.conf import settings as django_settings
from django.contrib import messages
from django.db import connection
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.core import storage
from apps.core.roles import admin_required
from apps.core.version import APP_VERSION

from .forms import ShopSettingsForm
from .models import ShopSettings

logger = logging.getLogger("motoshop")

BACKUP_DIR = django_settings.BACKUP_DIR
BACKUP_RETENTION = 30


def _display_path(path):
    """Show a path relative to the MotoShop folder when possible."""
    try:
        return Path(path).resolve().relative_to(Path(django_settings.PROJECT_ROOT).resolve()).as_posix()
    except (ValueError, OSError):
        return str(path)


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
    database_path = django_settings.DATABASES["default"]["NAME"]
    backup_path = f"{_display_path(BACKUP_DIR).rstrip('/')}/"
    return {
        "database_path": _display_path(database_path),
        "backup_path": backup_path,
        "data_folder": _display_path(django_settings.DATA_DIR),
        "mode": "SQLite · single computer",
        "last_backup": last_backup,
        "app_version": APP_VERSION,
    }


def _context(row, form=None):
    return {
        "page_title": "Settings",
        "page_subtitle": "Inventory preferences and local data.",
        "shop": _shop_dict(row),
        "form": form if form is not None else ShopSettingsForm(instance=row),
        "page_size_options": [
            {"value": "10", "label": "10 rows per page"},
            {"value": "25", "label": "25 rows per page"},
            {"value": "50", "label": "50 rows per page"},
        ],
        "storage": _storage(row),
    }


@admin_required
def index(request):
    row = ShopSettings.load()
    return render(request, "shop_settings/index.html", _context(row))


@admin_required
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


@admin_required
@require_POST
def backup(request):
    row = ShopSettings.load()
    try:
        connection.ensure_connection()
        target = storage.create_backup(
            dest_dir=BACKUP_DIR,
            source_connection=connection.connection,
            prefix="motoshop",
            validate_tables=storage.REQUIRED_APP_TABLES,
        )
        storage.prune_backups(BACKUP_DIR, prefix="motoshop-", keep=BACKUP_RETENTION)
        row.last_backup_at = timezone.now()
        row.save(update_fields=["last_backup_at", "updated_at"])
        messages.success(
            request, f"Database backed up to {_display_path(target)}."
        )
    except Exception:
        logger.exception("Database backup failed")
        messages.error(request, "The database backup could not be created.")
    return redirect(reverse("settings:index"))
