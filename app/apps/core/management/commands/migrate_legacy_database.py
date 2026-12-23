"""Safely copy the old database/db.sqlite3 into the data folder once."""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.core import storage


class Command(BaseCommand):
    help = (
        "Copy the legacy database/db.sqlite3 into the configured data folder "
        "(data/db.sqlite3). The original file is kept and an existing data "
        "database is never overwritten."
    )

    def handle(self, *args, **options):
        try:
            result = storage.migrate_legacy_database(settings.PROJECT_ROOT, settings.DATA_DIR)
        except Exception as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(result["message"])
        if result.get("backups_copied"):
            self.stdout.write(f"Copied {result['backups_copied']} old backup file(s).")
