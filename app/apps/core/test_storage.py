"""Tests for portable storage, backup, restore and legacy migration."""

import os
import sqlite3
import tempfile
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

from apps.core import storage


def make_motoshop_db(path, marker="original"):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(path))
    try:
        for table in storage.REQUIRED_APP_TABLES:
            connection.execute(f'CREATE TABLE IF NOT EXISTS "{table}" (id integer primary key)')
        connection.execute("CREATE TABLE IF NOT EXISTS marker (value text)")
        connection.execute("DELETE FROM marker")
        connection.execute("INSERT INTO marker (value) VALUES (?)", (marker,))
        connection.commit()
    finally:
        connection.close()
    return path


def read_marker(path):
    connection = sqlite3.connect(str(path))
    try:
        return connection.execute("SELECT value FROM marker").fetchone()[0]
    finally:
        connection.close()


class DataDirectoryTests(SimpleTestCase):
    def test_default_data_dir_is_data_under_project_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(storage.resolve_data_dir(root, {}), root.resolve() / "data")

    def test_environment_variable_overrides_data_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            custom = Path(tmp) / "Shop Data (Main)"
            result = storage.resolve_data_dir(Path(tmp) / "root", {"MOTOSHOP_DATA_DIR": str(custom)})
            self.assertEqual(result, custom.resolve())

    def test_ensure_data_dirs_creates_standard_folders_in_path_with_spaces(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "Moto Shop (Data) Folder"
            paths = storage.ensure_data_dirs(data_dir)
            for key in ("root", "backups", "logs"):
                self.assertTrue(paths[key].is_dir(), key)
            self.assertEqual(paths["database"].name, "db.sqlite3")
            self.assertEqual(paths["secret_key"].name, "secret_key.txt")

    def test_unwritable_data_path_raises_clear_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            blocker = Path(tmp) / "not-a-folder"
            blocker.write_text("file", encoding="utf-8")
            with self.assertRaises(RuntimeError):
                storage.ensure_data_dirs(blocker / "data")


class SecretKeyTests(SimpleTestCase):
    def test_secret_key_is_generated_once_and_reused(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "data"
            first = storage.load_or_create_secret_key(data_dir, {})
            second = storage.load_or_create_secret_key(data_dir, {})
            self.assertEqual(first, second)
            self.assertGreaterEqual(len(first), 50)
            self.assertNotIn("insecure", first.lower())
            stored = (data_dir / "secret_key.txt").read_text(encoding="utf-8").strip()
            self.assertEqual(stored, first)

    def test_environment_secret_key_takes_priority_without_writing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "data"
            key = storage.load_or_create_secret_key(data_dir, {"DJANGO_SECRET_KEY": "explicit-key"})
            self.assertEqual(key, "explicit-key")
            self.assertFalse((data_dir / "secret_key.txt").exists())

    def test_invalid_existing_secret_key_is_replaced(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "data"
            data_dir.mkdir()
            (data_dir / "secret_key.txt").write_text("short", encoding="utf-8")
            key = storage.load_or_create_secret_key(data_dir, {})
            self.assertGreaterEqual(len(key), 50)
            self.assertEqual(
                (data_dir / "secret_key.txt").read_text(encoding="utf-8").strip(), key
            )


class BackupAndRestoreTests(SimpleTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "Moto Shop (Test)"
        self.data = self.root / "data"
        self.paths = storage.ensure_data_dirs(self.data)
        self.db = make_motoshop_db(self.paths["database"], "current")
        self.backups = self.paths["backups"]

    def tearDown(self):
        self.temp.cleanup()

    def test_backup_is_valid_and_has_collision_resistant_names(self):
        first = storage.create_backup(
            self.backups,
            source_path=self.db,
            validate_tables=storage.REQUIRED_APP_TABLES,
            timestamp="20260101-120000",
        )
        second = storage.create_backup(
            self.backups,
            source_path=self.db,
            validate_tables=storage.REQUIRED_APP_TABLES,
            timestamp="20260101-120000",
        )
        self.assertNotEqual(first.name, second.name)
        self.assertTrue(first.name.startswith("motoshop-20260101-120000-"))
        self.assertTrue(storage.validate_sqlite_file(first, storage.REQUIRED_APP_TABLES)[0])
        self.assertEqual(read_marker(first), "current")

    def test_backup_retention_keeps_newest_and_other_prefixes(self):
        names = []
        for index in range(4):
            target = storage.create_backup(
                self.backups,
                source_path=self.db,
                timestamp=f"2026010{index + 1}-120000",
            )
            mtime = 1000 + index
            os.utime(target, (mtime, mtime))
            names.append(target)
        safety = storage.create_backup(
            self.backups, source_path=self.db, prefix="pre-restore", timestamp="20200101-000000"
        )
        os.utime(safety, (1, 1))
        removed = storage.prune_backups(self.backups, prefix="motoshop-", keep=2)
        self.assertEqual(len(removed), 2)
        remaining = sorted(p.name for p in self.backups.glob("motoshop-*.sqlite3"))
        self.assertEqual(remaining, sorted([names[2].name, names[3].name]))
        self.assertTrue(safety.exists())

    def test_restore_replaces_database_and_creates_safety_backup(self):
        backup = storage.create_backup(
            self.backups, source_path=self.db, validate_tables=storage.REQUIRED_APP_TABLES
        )
        make_motoshop_db(self.db, "changed later")
        result = storage.restore_database(backup, self.db, self.backups)
        self.assertEqual(read_marker(self.db), "current")
        safety = Path(result["safety_backup"])
        self.assertTrue(safety.is_file())
        self.assertEqual(read_marker(safety), "changed later")

    def test_invalid_backup_is_rejected_and_database_unchanged(self):
        bad = self.backups / "motoshop-bad.sqlite3"
        bad.write_bytes(b"this is not sqlite")
        with self.assertRaises(ValueError):
            storage.restore_database(bad, self.db, self.backups)
        self.assertEqual(read_marker(self.db), "current")

    def test_missing_tables_backup_is_rejected(self):
        other = self.root / "other.sqlite3"
        connection = sqlite3.connect(str(other))
        connection.execute("CREATE TABLE unrelated (id integer)")
        connection.commit()
        connection.close()
        with self.assertRaises(ValueError):
            storage.restore_database(other, self.db, self.backups)
        self.assertEqual(read_marker(self.db), "current")

    def test_failed_replace_keeps_original_database_and_safety_backup(self):
        backup = storage.create_backup(
            self.backups, source_path=self.db, validate_tables=storage.REQUIRED_APP_TABLES
        )
        make_motoshop_db(self.db, "changed later")
        real_replace = os.replace

        def fail_database_replace(source, destination):
            if Path(destination) == self.db:
                raise OSError("simulated lock")
            return real_replace(source, destination)

        with mock.patch("apps.core.storage.os.replace", side_effect=fail_database_replace):
            with self.assertRaises(RuntimeError):
                storage.restore_database(backup, self.db, self.backups)
        self.assertEqual(read_marker(self.db), "changed later")
        safety_files = list(self.backups.glob("pre-restore-*.sqlite3"))
        self.assertEqual(len(safety_files), 1)
        self.assertEqual(read_marker(safety_files[0]), "changed later")


class LegacyMigrationTests(SimpleTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "Moto Shop (Legacy)"
        self.legacy = make_motoshop_db(self.root / "database" / "db.sqlite3", "legacy-data")
        self.legacy_backups = self.root / "database" / "backups"
        self.legacy_backups.mkdir(parents=True)
        (self.legacy_backups / "old-backup.sqlite3").write_bytes(self.legacy.read_bytes())
        self.data = self.root / "data"

    def tearDown(self):
        self.temp.cleanup()

    def test_legacy_database_is_copied_and_original_is_kept(self):
        result = storage.migrate_legacy_database(self.root, self.data)
        self.assertTrue(result["migrated"])
        new_db = self.data / "db.sqlite3"
        self.assertTrue(new_db.is_file())
        self.assertEqual(read_marker(new_db), "legacy-data")
        self.assertTrue(self.legacy.is_file())
        self.assertTrue((self.data / "backups" / "old-backup.sqlite3").is_file())
        self.assertEqual(result["backups_copied"], 1)

    def test_existing_data_database_is_never_overwritten(self):
        existing = make_motoshop_db(self.data / "db.sqlite3", "new-data")
        result = storage.migrate_legacy_database(self.root, self.data)
        self.assertFalse(result["migrated"])
        self.assertEqual(read_marker(existing), "new-data")
        self.assertEqual(read_marker(self.legacy), "legacy-data")

    def test_invalid_legacy_database_is_not_copied_or_deleted(self):
        self.legacy.write_bytes(b"broken sqlite file")
        with self.assertRaises(RuntimeError):
            storage.migrate_legacy_database(self.root, self.data)
        self.assertTrue(self.legacy.is_file())
        self.assertEqual(self.legacy.read_bytes(), b"broken sqlite file")
        self.assertFalse((self.data / "db.sqlite3").exists())

    def test_no_legacy_database_does_nothing(self):
        self.legacy.unlink()
        result = storage.migrate_legacy_database(self.root, self.data)
        self.assertFalse(result["migrated"])
        self.assertFalse((self.data / "db.sqlite3").exists())
