"""Safe application updates for the portable MotoShop distribution (stdlib only).

An update package is a folder named ``update`` placed next to ``launcher.py``:

    update/app/       new Django application (required)
    update/runtime/   new bundled Python runtime (optional)

The update never writes into ``data/`` except to add a safety backup. Steps:

1. Validate the update package and make a verified pre-update database backup.
2. Keep the current app/ and runtime/ folders as ``*.previous-<stamp>``.
3. Swap in the new app/ and runtime/ folders.
4. Run Django migrations with the new app and bundled runtime.
5. Start the new app on a temporary local port and check its health endpoint.
6. On any failure: put the previous app/runtime back and restore the pre-update
   database backup (a second safety backup is made first).

The function returns a dict with the backup and previous-release paths.
"""

from __future__ import annotations

import os
import secrets
import shutil
import socket
import subprocess
import time
import urllib.request
from datetime import datetime
from pathlib import Path

from . import storage

HOST = "127.0.0.1"


class UpdateError(RuntimeError):
    """Raised when an update cannot be completed safely."""


def _default_log(message):
    print(message)


def _make_timestamp(timestamp=None):
    if timestamp:
        return timestamp
    return datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)


def _ignore_dev_files(directory, names):
    ignored = []
    for name in names:
        lower = name.lower()
        if (
            lower == "__pycache__"
            or lower.endswith((".pyc", ".pyo"))
            or lower in {"thumbs.db", ".ds_store"}
            or lower.startswith(".tmp")
        ):
            ignored.append(name)
    return ignored


def validate_update_package(update_dir):
    """Check the update folder. Returns ``(app_source, runtime_source_or_None)``."""
    update_dir = Path(update_dir)
    if not update_dir.is_dir():
        raise UpdateError(
            f"The update folder was not found: {update_dir}. "
            "Extract the update ZIP into the MotoShop folder first."
        )
    app_source = update_dir / "app"
    if not (app_source / "manage.py").is_file() or not (
        app_source / "config" / "settings.py"
    ).is_file():
        raise UpdateError(
            "The update package is incomplete: update\\app\\manage.py or "
            "update\\app\\config\\settings.py is missing."
        )
    runtime_source = update_dir / "runtime"
    if runtime_source.is_dir() and (runtime_source / "Python" / "python.exe").is_file():
        return app_source, runtime_source
    return app_source, None


def _default_python(root):
    bundled = Path(root) / "runtime" / "Python" / "python.exe"
    if bundled.is_file():
        return bundled
    import sys

    return Path(sys.executable)


def _env_for(root, data_dir):
    env = os.environ.copy()
    env["MOTOSHOP_DATA_DIR"] = str(Path(data_dir))
    env["DJANGO_SETTINGS_MODULE"] = "config.settings"
    env["DJANGO_DEBUG"] = "0"
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def _run_migrations(root, python_exe, env):
    command = [
        str(python_exe),
        str(Path(root) / "app" / "manage.py"),
        "migrate",
        "--noinput",
    ]
    result = subprocess.run(
        command,
        cwd=str(Path(root) / "app"),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=300,
    )
    return result


def _free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((HOST, 0))
        return sock.getsockname()[1]


def _health_ok(port, timeout=1.5):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"http://{HOST}:{port}/health/", timeout=timeout) as response:
            body = response.read(128).decode("utf-8", "replace")
            return response.status == 200 and body.startswith("MotoShop")
    except Exception:
        return False


def _verify_start(root, python_exe, env, timeout=45.0):
    """Start the new app on a free local port, check /health/, then stop it."""
    port = _free_port()
    command = [
        str(python_exe),
        str(Path(root) / "app" / "serve.py"),
        "--host",
        HOST,
        "--port",
        str(port),
    ]
    process = subprocess.Popen(
        command,
        cwd=str(Path(root) / "app"),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if process.poll() is not None:
                return False
            if _health_ok(port):
                return True
            time.sleep(0.25)
        return False
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass


def _remove_path(path):
    path = Path(path)
    if path.is_dir():
        shutil.rmtree(path, ignore_errors=True)
    elif path.exists():
        try:
            path.unlink()
        except OSError:
            pass


def _cleanup_old_previous(root, keep=1):
    """Remove older app.previous-*/runtime.previous-* folders (best effort)."""
    root = Path(root)
    for pattern in ("app.previous-*", "runtime.previous-*"):
        folders = sorted(
            (p for p in root.glob(pattern) if p.is_dir()),
            key=lambda p: (p.stat().st_mtime, p.name),
            reverse=True,
        )
        for old in folders[keep:]:
            shutil.rmtree(old, ignore_errors=True)


def apply_update(
    root,
    update_dir=None,
    python_executable=None,
    log=None,
    migrate_runner=None,
    verify_runner=None,
    timestamp=None,
):
    """Apply an update package. Returns a dict on success, raises UpdateError.

    ``migrate_runner(root, python_exe, env)`` and ``verify_runner(root, python_exe, env)``
    may be replaced in tests.
    """
    log = log or _default_log
    root = Path(root).resolve()
    update_dir = Path(update_dir) if update_dir else root / "update"
    app_dir = root / "app"
    runtime_dir = root / "runtime"
    data_dir = storage.resolve_data_dir(root)
    paths = storage.data_paths(data_dir)
    db_path = paths["database"]
    backup_dir = paths["backups"]
    stamp = _make_timestamp(timestamp)
    python_exe = Path(python_executable) if python_executable else _default_python(root)

    if not (app_dir / "manage.py").is_file():
        raise UpdateError(f"The current MotoShop installation is missing {app_dir}.")
    app_source, runtime_source = validate_update_package(update_dir)
    storage.ensure_data_dirs(data_dir)

    # 1. Pre-update backup. Never touch app files if this fails.
    pre_update_backup = None
    if db_path.is_file() and db_path.stat().st_size > 0:
        try:
            pre_update_backup = storage.create_backup(
                dest_dir=backup_dir,
                source_path=db_path,
                prefix="pre-update",
                validate_tables=storage.REQUIRED_APP_TABLES,
                timestamp=timestamp,
            )
        except Exception as exc:
            raise UpdateError(
                f"The automatic backup before the update failed: {exc}. "
                "MotoShop was not changed."
            ) from exc
        log(f"Pre-update backup created: {pre_update_backup.name}")

    env = _env_for(root, data_dir)
    migrate_runner = migrate_runner or _run_migrations
    verify_runner = verify_runner or _verify_start

    previous_app = root / f"app.previous-{stamp}"
    previous_runtime = root / f"runtime.previous-{stamp}"
    app_staging = root / f"app.update-{stamp}"
    runtime_staging = root / f"runtime.update-{stamp}"
    app_swapped = False
    runtime_swapped = False

    def rollback(reason):
        log(f"Update failed: {reason}")
        # Put the application code back first.
        if app_swapped:
            failed_app = root / f"app.failed-{stamp}"
            try:
                if failed_app.exists():
                    _remove_path(failed_app)
                os.replace(app_dir, failed_app)
            except OSError as exc:
                log(f"Warning: could not move the failed app folder: {exc}")
            try:
                if not app_dir.exists() and previous_app.exists():
                    os.replace(previous_app, app_dir)
            except OSError as exc:
                log(f"Warning: could not restore the previous app folder: {exc}")
        if runtime_swapped:
            failed_runtime = root / f"runtime.failed-{stamp}"
            try:
                if failed_runtime.exists():
                    _remove_path(failed_runtime)
                os.replace(runtime_dir, failed_runtime)
            except OSError as exc:
                log(f"Warning: could not move the failed runtime folder: {exc}")
            try:
                if not runtime_dir.exists() and previous_runtime.exists():
                    os.replace(previous_runtime, runtime_dir)
            except OSError as exc:
                log(f"Warning: could not restore the previous runtime folder: {exc}")
        # Restore the database only after the previous code is back.
        if pre_update_backup is not None:
            try:
                storage.restore_database(
                    pre_update_backup,
                    db_path,
                    backup_dir,
                    safety_prefix="pre-rollback",
                )
                log(f"Database restored from pre-update backup: {pre_update_backup.name}")
            except Exception as exc:  # keep the backup, report clearly
                log(
                    "Warning: the database could not be restored automatically: "
                    f"{exc}. The backup is kept at {pre_update_backup}"
                )
        _remove_path(app_staging)
        _remove_path(runtime_staging)
        raise UpdateError(reason)

    # 2. Stage the new code next to the current code.
    try:
        if app_staging.exists():
            _remove_path(app_staging)
        shutil.copytree(app_source, app_staging, ignore=_ignore_dev_files)
        if runtime_source is not None:
            if runtime_staging.exists():
                _remove_path(runtime_staging)
            shutil.copytree(runtime_source, runtime_staging, ignore=_ignore_dev_files)
    except Exception as exc:
        _remove_path(app_staging)
        _remove_path(runtime_staging)
        raise UpdateError(f"The update package could not be copied: {exc}") from exc

    # 3. Swap app/ and (if present) runtime/.
    try:
        if previous_app.exists():
            _remove_path(previous_app)
        os.replace(app_dir, previous_app)
        os.replace(app_staging, app_dir)
        app_swapped = True
        if runtime_source is not None:
            if previous_runtime.exists():
                _remove_path(previous_runtime)
            os.replace(runtime_dir, previous_runtime)
            os.replace(runtime_staging, runtime_dir)
            runtime_swapped = True
            log("New application and Python runtime installed.")
        else:
            log("New application installed (runtime unchanged).")
        if runtime_source is not None:
            python_exe = root / "runtime" / "Python" / "python.exe"
    except Exception as exc:
        rollback(f"The new files could not be put in place: {exc}")
        raise  # pragma: no cover - rollback raises UpdateError

    # 4. Migrations must succeed.
    try:
        migration_result = migrate_runner(root, python_exe, env)
        if isinstance(migration_result, bool):
            migration_ok = migration_result
            migration_detail = "" if migration_ok else "migrations returned failure"
        else:
            migration_ok = migration_result.returncode == 0
            migration_detail = (
                (migration_result.stderr or "") + "\n" + (migration_result.stdout or "")
            ).strip()[-1000:]
    except Exception as exc:
        migration_ok = False
        migration_detail = str(exc)

    if not migration_ok:
        rollback(
            "The database update failed, so the previous version was restored. "
            f"Details: {migration_detail or 'migration error'}"
        )

    # 5. Verify the new app starts and answers the MotoShop health check.
    try:
        verify_ok = bool(verify_runner(root, python_exe, env))
    except Exception as exc:
        verify_ok = False
        log(f"Startup verification error: {exc}")
    if not verify_ok:
        rollback(
            "The new version did not start correctly, so the previous version was restored."
        )

    _cleanup_old_previous(root, keep=1)
    log("Update completed successfully. Business data was kept.")
    return {
        "version_stamp": stamp,
        "backup": str(pre_update_backup) if pre_update_backup else None,
        "previous_app": str(previous_app),
        "previous_runtime": str(previous_runtime) if runtime_swapped else None,
    }
