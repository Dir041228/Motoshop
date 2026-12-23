"""Portable data storage helpers for MotoShop (stdlib only).

These helpers are shared by Django settings, the launcher and the updater.
They must not import Django or any third-party package so the launcher can use
them before Django is ready.

Layout of the persistent data directory (default ``<project root>/data``):

    data/db.sqlite3        SQLite database
    data/backups/          verified SQLite backups
    data/logs/             launcher and application logs
    data/secret_key.txt    generated Django secret key
"""

from __future__ import annotations

import os
import secrets
import sqlite3
from datetime import datetime
from pathlib import Path

DATA_DIR_ENV = "MOTOSHOP_DATA_DIR"
DB_FILENAME = "db.sqlite3"
SECRET_KEY_FILENAME = "secret_key.txt"

# Tables that every valid MotoShop database must contain. Used to reject a
# backup, or a legacy database, that is not a MotoShop database.
REQUIRED_APP_TABLES = (
    "django_migrations",
    "inventory_category",
    "inventory_product",
    "inventory_stockmovement",
    "sales_transaction",
    "sales_transactionitem",
    "shop_settings_shopsettings",
)


def resolve_data_dir(project_root, environ=None):
    """Return the data directory from MOTOSHOP_DATA_DIR or ``project_root/data``."""
    env = os.environ if environ is None else environ
    raw = (env.get(DATA_DIR_ENV) or "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    return Path(project_root).resolve() / "data"


def data_paths(data_dir):
    """Return the standard paths inside ``data_dir`` (as strings are not needed)."""
    root = Path(data_dir)
    return {
        "root": root,
        "database": root / DB_FILENAME,
        "backups": root / "backups",
        "logs": root / "logs",
        "secret_key": root / SECRET_KEY_FILENAME,
    }


def _probe_writable(path):
    probe = path / f".write-test-{os.getpid()}-{secrets.token_hex(4)}"
    try:
        with open(probe, "w", encoding="utf-8") as handle:
            handle.write("ok")
    finally:
        try:
            probe.unlink()
        except OSError:
            pass


def ensure_data_dirs(data_dir):
    """Create data/, data/backups/ and data/logs/ and prove they are writable."""
    paths = data_paths(data_dir)
    for key in ("root", "backups", "logs"):
        directory = paths[key]
        try:
            directory.mkdir(parents=True, exist_ok=True)
            _probe_writable(directory)
        except OSError as exc:
            raise RuntimeError(
                f"Cannot write to data folder {directory}: {exc}"
            ) from exc
    return paths


def load_or_create_secret_key(data_dir, environ=None):
    """Load the persistent secret key, or create it once with safe randomness.

    ``DJANGO_SECRET_KEY`` in the environment wins (useful for tests/deployment).
    The stored key is never regenerated while it exists and is valid.
    """
    env = os.environ if environ is None else environ
    env_key = (env.get("DJANGO_SECRET_KEY") or "").strip()
    if env_key:
        return env_key

    path = data_paths(data_dir)["secret_key"]
    path.parent.mkdir(parents=True, exist_ok=True)

    def read_valid():
        try:
            key = path.read_text(encoding="utf-8").strip()
        except OSError:
            return ""
        if len(key) >= 50 and "insecure" not in key.lower():
            return key
        return ""

    existing = read_valid()
    if existing:
        return existing

    new_key = secrets.token_urlsafe(64)
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        # Another process created it first, or the file is invalid/empty.
        existing = read_valid()
        if existing:
            return existing
        temp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
        temp.write_text(new_key, encoding="utf-8")
        os.replace(temp, path)
        return new_key
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(new_key)
    return new_key


def validate_sqlite_file(path, required_tables=()):
    """Return ``(ok, message)`` after an integrity check of a SQLite file."""
    path = Path(path)
    if not path.is_file():
        return False, "file does not exist"
    if path.stat().st_size == 0:
        return False, "file is empty"
    try:
        uri = f"{path.resolve().as_uri()}?mode=ro"
        connection = sqlite3.connect(uri, uri=True, timeout=10)
        try:
            row = connection.execute("PRAGMA integrity_check").fetchone()
            if not row or str(row[0]).lower() != "ok":
                return False, "integrity check failed"
            if required_tables:
                existing = {
                    row[0]
                    for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type = 'table'"
                    )
                }
                missing = [name for name in required_tables if name not in existing]
                if missing:
                    return False, "missing tables: " + ", ".join(missing)
        finally:
            connection.close()
    except sqlite3.Error as exc:
        return False, f"not a readable SQLite database ({exc})"
    return True, "ok"


def _copy_sqlite_via_backup(source_connection, target_path):
    """Copy an open SQLite connection into ``target_path`` with the backup API."""
    target_path = Path(target_path)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_connection = sqlite3.connect(str(target_path), timeout=20)
    try:
        source_connection.backup(target_connection)
        target_connection.commit()
    finally:
        target_connection.close()


def create_backup(
    dest_dir,
    source_path=None,
    prefix="motoshop",
    source_connection=None,
    validate_tables=(),
    timestamp=None,
):
    """Create and verify a SQLite backup with a collision-resistant file name.

    Pass either ``source_path`` (file path) or ``source_connection`` (an open
    sqlite3 connection, such as Django's live connection). Returns the Path of
    the new backup file. The backup is written to a temporary file, verified,
    then renamed into place so a partial file never appears in ``backups/``.
    """
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    stamp = timestamp or datetime.now().strftime("%Y%m%d-%H%M%S")
    name = ""
    while True:
        name = f"{prefix}-{stamp}-{secrets.token_hex(4)}.sqlite3"
        target = dest_dir / name
        if not target.exists():
            break

    temp = dest_dir / f".{name}.tmp"
    if temp.exists():
        temp.unlink()
    own_connection = None
    try:
        if source_connection is not None:
            connection = source_connection
        else:
            if source_path is None:
                raise ValueError("source_path or source_connection is required")
            source_path = Path(source_path)
            if not source_path.is_file():
                raise FileNotFoundError(f"Database file not found: {source_path}")
            connection = sqlite3.connect(str(source_path), timeout=20)
            own_connection = connection
        _copy_sqlite_via_backup(connection, temp)
    finally:
        if own_connection is not None:
            own_connection.close()

    ok, message = validate_sqlite_file(temp, validate_tables)
    if not ok:
        temp.unlink(missing_ok=True)
        raise RuntimeError(f"Backup verification failed: {message}")
    os.replace(temp, target)
    return target


def prune_backups(backup_dir, prefix="motoshop-", keep=30):
    """Keep the newest ``keep`` backups with ``prefix`` and delete older ones.

    Safety backups (different prefixes) are never pruned here. Returns the list
    of deleted paths.
    """
    backup_dir = Path(backup_dir)
    if not backup_dir.is_dir() or keep < 0:
        return []
    candidates = sorted(
        (
            path
            for path in backup_dir.iterdir()
            if path.is_file()
            and path.name.startswith(prefix)
            and path.name.endswith(".sqlite3")
            and not path.name.startswith(".")
        ),
        key=lambda path: (path.stat().st_mtime, path.name),
        reverse=True,
    )
    removed = []
    for old in candidates[keep:]:
        try:
            old.unlink()
            removed.append(old)
        except OSError:
            pass
    return removed


def _remove_sqlite_sidecars(db_path):
    for suffix in ("-wal", "-shm", "-journal"):
        sidecar = Path(str(db_path) + suffix)
        try:
            sidecar.unlink()
        except FileNotFoundError:
            pass
        except OSError:
            pass


def restore_database(backup_path, db_path, backup_dir, safety_prefix="pre-restore"):
    """Safely replace ``db_path`` with a validated backup.

    Order of operations:
    1. Validate the selected backup (integrity + MotoShop tables).
    2. Make and verify a safety backup of the current database.
    3. Build a verified staging copy, then atomically replace the database.
    4. Verify the restored file. On any failure the original is kept (or put
       back from the safety backup), and the safety backup is not deleted.

    The caller must close all open database connections first (the management
    command and launcher do this).
    """
    backup_path = Path(backup_path)
    db_path = Path(db_path)
    backup_dir = Path(backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=True)

    ok, message = validate_sqlite_file(backup_path, REQUIRED_APP_TABLES)
    if not ok:
        raise ValueError(f"Selected backup is not valid: {message}")

    safety = None
    if db_path.is_file() and db_path.stat().st_size > 0:
        safety = create_backup(
            dest_dir=backup_dir,
            source_path=db_path,
            prefix=safety_prefix,
            validate_tables=REQUIRED_APP_TABLES,
        )

    staging = db_path.with_name(f".{db_path.name}.restore.tmp")
    staging.unlink(missing_ok=True)
    source = sqlite3.connect(str(backup_path), timeout=20)
    try:
        _copy_sqlite_via_backup(source, staging)
    finally:
        source.close()

    ok, message = validate_sqlite_file(staging, REQUIRED_APP_TABLES)
    if not ok:
        staging.unlink(missing_ok=True)
        raise RuntimeError(f"Staged restore failed verification: {message}")

    db_path.parent.mkdir(parents=True, exist_ok=True)
    _remove_sqlite_sidecars(db_path)
    try:
        os.replace(staging, db_path)
    except OSError as exc:
        staging.unlink(missing_ok=True)
        raise RuntimeError(
            f"Could not replace the database file ({exc}). "
            "Close every MotoShop window and try again."
        ) from exc

    ok, message = validate_sqlite_file(db_path, REQUIRED_APP_TABLES)
    if not ok:
        if safety is not None:
            try:
                restore_database(safety, db_path, backup_dir, safety_prefix="recovered")
            except Exception:  # pragma: no cover - last-resort recovery
                pass
        raise RuntimeError(f"Restored database failed verification: {message}")

    return {
        "database": str(db_path),
        "source": str(backup_path),
        "safety_backup": str(safety) if safety else None,
    }


def migrate_legacy_database(project_root, data_dir):
    """One-time safe copy of the old ``database/db.sqlite3`` into ``data/``.

    - Does nothing when there is no legacy database.
    - Never overwrites an existing ``data/db.sqlite3``.
    - Validates the copied database before using it.
    - Keeps the original legacy database in place.
    Returns a dict describing what happened.
    """
    project_root = Path(project_root)
    data_dir = Path(data_dir)
    data_paths_map = data_paths(data_dir)
    db_path = data_paths_map["database"]
    legacy_db = project_root / "database" / "db.sqlite3"
    result = {"migrated": False, "backups_copied": 0, "message": ""}

    if not legacy_db.is_file():
        result["message"] = "No legacy database to migrate."
        return result
    if db_path.exists():
        result["message"] = "A database already exists in the data folder. Nothing changed."
        return result

    ensure_data_dirs(data_dir)
    ok, message = validate_sqlite_file(legacy_db, REQUIRED_APP_TABLES)
    if not ok:
        raise RuntimeError(
            f"The existing database at {legacy_db} could not be validated: {message}. "
            "It was not moved and not changed."
        )

    temp = db_path.with_name(f".{db_path.name}.legacy.tmp")
    temp.unlink(missing_ok=True)
    source = sqlite3.connect(str(legacy_db), timeout=20)
    try:
        _copy_sqlite_via_backup(source, temp)
    finally:
        source.close()

    ok, message = validate_sqlite_file(temp, REQUIRED_APP_TABLES)
    if not ok:
        temp.unlink(missing_ok=True)
        raise RuntimeError(
            f"The copied database failed verification: {message}. "
            "The original database was not changed."
        )
    try:
        if db_path.exists():
            temp.unlink(missing_ok=True)
            result["message"] = "A database already exists in the data folder. Nothing changed."
            return result
        os.replace(temp, db_path)
    except OSError as exc:
        temp.unlink(missing_ok=True)
        raise RuntimeError(f"Could not copy the database into {db_path}: {exc}") from exc

    ok, message = validate_sqlite_file(db_path, REQUIRED_APP_TABLES)
    if not ok:
        db_path.unlink(missing_ok=True)
        raise RuntimeError(
            f"The new database failed verification: {message}. "
            "The original database was kept."
        )

    # Copy any old backups without overwriting existing files.
    legacy_backups = project_root / "database" / "backups"
    if legacy_backups.is_dir():
        for old in legacy_backups.glob("*.sqlite3"):
            target = data_paths_map["backups"] / old.name
            if not target.exists():
                try:
                    target.write_bytes(old.read_bytes())
                    result["backups_copied"] += 1
                except OSError:
                    pass

    result["migrated"] = True
    result["message"] = (
        f"Existing database copied to {db_path} and verified. "
        "The original file was kept."
    )
    return result


def list_backups(backup_dir):
    """Return backup files newest first."""
    backup_dir = Path(backup_dir)
    if not backup_dir.is_dir():
        return []
    files = [
        path
        for path in backup_dir.iterdir()
        if path.is_file()
        and path.suffix == ".sqlite3"
        and not path.name.startswith(".")
    ]
    return sorted(files, key=lambda path: (path.stat().st_mtime, path.name), reverse=True)
