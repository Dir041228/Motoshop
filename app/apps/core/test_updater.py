"""Tests for the safe update workflow."""

import os
import sqlite3
import tempfile
from pathlib import Path

from django.test import SimpleTestCase

from apps.core import storage, updater


def make_db(path, marker="original"):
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


class UpdateTests(SimpleTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "Moto Shop (Portable)"
        self.app = self.root / "app"
        (self.app / "config").mkdir(parents=True)
        (self.app / "manage.py").write_text("# old manage\n", encoding="utf-8")
        (self.app / "config" / "settings.py").write_text("# old settings\n", encoding="utf-8")
        (self.app / "old_only.txt").write_text("old", encoding="utf-8")
        self.runtime = self.root / "runtime" / "Python"
        self.runtime.mkdir(parents=True)
        (self.runtime / "python.exe").write_bytes(b"old-runtime")
        self.data = self.root / "data"
        self.db = make_db(self.data / "db.sqlite3", "original-data")
        self.update_dir = self.root / "update"
        (self.update_dir / "app" / "config").mkdir(parents=True)
        (self.update_dir / "app" / "manage.py").write_text("# new manage\n", encoding="utf-8")
        (self.update_dir / "app" / "config" / "settings.py").write_text(
            "# new settings\n", encoding="utf-8"
        )
        (self.update_dir / "app" / "new_only.txt").write_text("new", encoding="utf-8")
        self.logs = []

    def tearDown(self):
        self.temp.cleanup()

    def log(self, message):
        self.logs.append(str(message))

    def test_update_replaces_app_and_preserves_data_and_previous_release(self):
        result = updater.apply_update(
            self.root,
            self.update_dir,
            python_executable=Path("python"),
            log=self.log,
            migrate_runner=lambda root, python, env: True,
            verify_runner=lambda root, python, env: True,
            timestamp="20260101-100000-abcd",
        )
        self.assertTrue((self.app / "new_only.txt").is_file())
        self.assertFalse((self.app / "old_only.txt").exists())
        self.assertEqual(read_marker(self.db), "original-data")
        self.assertTrue(Path(result["previous_app"]).is_dir())
        backup = Path(result["backup"])
        self.assertTrue(backup.is_file())
        self.assertEqual(read_marker(backup), "original-data")
        self.assertTrue(backup.name.startswith("pre-update-"))
        # Runtime folder stays when the package does not include one.
        self.assertEqual((self.runtime / "python.exe").read_bytes(), b"old-runtime")

    def test_failed_migration_restores_previous_app_and_database(self):
        def failing_migration(root, python, env):
            # Pretend a migration changed the database before failing.
            make_db(Path(env["MOTOSHOP_DATA_DIR"]) / "db.sqlite3", "broken-migration")
            return False

        with self.assertRaises(updater.UpdateError):
            updater.apply_update(
                self.root,
                self.update_dir,
                python_executable=Path("python"),
                log=self.log,
                migrate_runner=failing_migration,
                verify_runner=lambda root, python, env: True,
                timestamp="20260101-100000-fail",
            )
        self.assertTrue((self.app / "old_only.txt").is_file())
        self.assertFalse((self.app / "new_only.txt").exists())
        self.assertEqual(read_marker(self.db), "original-data")
        backups = list((self.data / "backups").glob("pre-update-*.sqlite3"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(read_marker(backups[0]), "original-data")

    def test_failed_startup_verification_restores_previous_release(self):
        with self.assertRaises(updater.UpdateError):
            updater.apply_update(
                self.root,
                self.update_dir,
                python_executable=Path("python"),
                log=self.log,
                migrate_runner=lambda root, python, env: True,
                verify_runner=lambda root, python, env: False,
                timestamp="20260101-100000-badstart",
            )
        self.assertTrue((self.app / "old_only.txt").is_file())
        self.assertFalse((self.app / "new_only.txt").exists())
        self.assertEqual(read_marker(self.db), "original-data")

    def test_invalid_update_package_does_not_change_anything(self):
        bad_update = self.root / "bad_update"
        bad_update.mkdir()
        with self.assertRaises(updater.UpdateError):
            updater.apply_update(
                self.root,
                bad_update,
                log=self.log,
                migrate_runner=lambda *args: True,
                verify_runner=lambda *args: True,
            )
        self.assertTrue((self.app / "old_only.txt").is_file())
        self.assertEqual(read_marker(self.db), "original-data")

    def test_failed_pre_update_backup_stops_update_without_touching_app(self):
        self.db.write_bytes(b"not a sqlite file")
        with self.assertRaises(updater.UpdateError):
            updater.apply_update(
                self.root,
                self.update_dir,
                log=self.log,
                migrate_runner=lambda *args: True,
                verify_runner=lambda *args: True,
            )
        self.assertTrue((self.app / "old_only.txt").is_file())
        self.assertFalse((self.app / "new_only.txt").exists())

    def test_runtime_folder_is_replaced_when_in_update_package(self):
        new_runtime = self.update_dir / "runtime" / "Python"
        new_runtime.mkdir(parents=True)
        (new_runtime / "python.exe").write_bytes(b"new-runtime")
        result = updater.apply_update(
            self.root,
            self.update_dir,
            log=self.log,
            migrate_runner=lambda root, python, env: True,
            verify_runner=lambda root, python, env: True,
            timestamp="20260101-100000-rt",
        )
        self.assertEqual((self.runtime / "python.exe").read_bytes(), b"new-runtime")
        self.assertTrue(Path(result["previous_runtime"]).is_dir())
        self.assertEqual(
            (Path(result["previous_runtime"]) / "Python" / "python.exe").read_bytes(),
            b"old-runtime",
        )
        self.assertEqual(read_marker(self.db), "original-data")
