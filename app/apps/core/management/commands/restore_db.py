"""Restore a verified SQLite backup with MotoShop stopped."""

from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connections

from apps.core import storage
from apps.core.instance_lock import is_instance_running


class Command(BaseCommand):
    help = (
        "Restore the MotoShop database from a backup file in data/backups/. "
        "MotoShop must be closed. A safety backup of the current database is "
        "made first, and the current database is kept if restoration fails."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "backup",
            help="Backup file name in data/backups/ or a full path to a .sqlite3 file.",
        )
        parser.add_argument(
            "--yes",
            action="store_true",
            help="Confirm that the current database will be replaced.",
        )

    def handle(self, *args, **options):
        if not options["yes"]:
            raise CommandError(
                "Restoring replaces the current database. Close MotoShop, then run "
                "this command with --yes: manage.py restore_db <backup> --yes"
            )
        if is_instance_running():
            raise CommandError(
                "MotoShop is running. Close it before restoring a backup."
            )

        backup_arg = options["backup"]
        candidate = Path(backup_arg)
        if not candidate.is_file():
            candidate = Path(settings.BACKUP_DIR) / backup_arg
        if not candidate.is_file():
            raise CommandError(f"Backup file not found: {backup_arg}")

        db_path = Path(settings.DATABASES["default"]["NAME"])
        connections.close_all()
        try:
            result = storage.restore_database(
                candidate,
                db_path,
                settings.BACKUP_DIR,
                safety_prefix="pre-restore",
            )
        except Exception as exc:
            raise CommandError(
                f"Restore failed: {exc}. The current database was not deleted."
            ) from exc

        self.stdout.write(f"Backup restored: {candidate.name}")
        if result.get("safety_backup"):
            self.stdout.write(
                f"Previous database saved as: {Path(result['safety_backup']).name}"
            )
