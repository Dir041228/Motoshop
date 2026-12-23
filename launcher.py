"""One-click portable launcher for MotoShop.

Starts the local Waitress server on 127.0.0.1, waits until MotoShop answers its
health check, then opens the shop in the default browser. Works fully offline.

Run it with the bundled runtime (``runtime\\Python\\python.exe launcher.py``)
or double-click ``launch_motoshop.bat``. Extra modes used by the small batch
files in the same folder:

    launcher.py --restore [backup-file]   restore a backup (MotoShop closed)
    launcher.py --update [update-folder]  apply an update package (MotoShop closed)
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
APP_DIR = ROOT_DIR / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from apps.core import storage, updater  # noqa: E402
from apps.core.instance_lock import (  # noqa: E402
    acquire_instance_lock,
    is_instance_running,
)

HOST = "127.0.0.1"
DEFAULT_PORT = 8000
PORT_SCAN_LIMIT = 20
STARTUP_TIMEOUT = 60.0
APP_NAME = "MotoShop"
LOG_MAX_BYTES = 1_000_000

# Windows job object so the server dies if the launcher window is closed.
_JOB_HANDLES = []


@dataclass
class Paths:
    root: Path
    app: Path
    runtime_python: Path
    data: Path
    backups: Path
    logs: Path
    database: Path
    secret_key: Path
    state_file: Path
    launcher_log: Path
    server_log: Path


def resolve_paths(root=None, environ=None):
    root = Path(root or ROOT_DIR).resolve()
    data = storage.resolve_data_dir(root, environ)
    data_paths = storage.data_paths(data)
    return Paths(
        root=root,
        app=root / "app",
        runtime_python=root / "runtime" / "Python" / "python.exe",
        data=data,
        backups=data_paths["backups"],
        logs=data_paths["logs"],
        database=data_paths["database"],
        secret_key=data_paths["secret_key"],
        state_file=data / "server.json",
        launcher_log=data_paths["logs"] / "launcher.log",
        server_log=data_paths["logs"] / "server.log",
    )


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------


def log_line(log_path, message):
    """Append one line to a log file. Never raises and never logs secrets."""
    try:
        path = Path(log_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(f"{stamp} {message}\n")
    except OSError:
        pass


def rotate_log(log_path, max_bytes=LOG_MAX_BYTES):
    """Keep one old log file when the current log gets big."""
    try:
        path = Path(log_path)
        if path.is_file() and path.stat().st_size > max_bytes:
            old = path.with_name(path.name + ".1")
            if old.exists():
                old.unlink()
            path.replace(old)
    except OSError:
        pass


def read_log_tail(log_path, lines=8):
    try:
        content = Path(log_path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return "\n".join(content.splitlines()[-lines:])


# ---------------------------------------------------------------------------
# Python runtime selection and commands
# ---------------------------------------------------------------------------


def is_development_checkout(root):
    return (Path(root) / "DEVELOPMENT").is_file()


def resolve_python(root=None, fallback=None):
    """Return ``(python_path, error_message)``.

    The bundled runtime always wins. A missing runtime is an error in a client
    package; only a checkout with the DEVELOPMENT marker may use local Python.
    """
    root = Path(root or ROOT_DIR)
    bundled = root / "runtime" / "Python" / "python.exe"
    if bundled.is_file():
        return bundled, None
    if is_development_checkout(root):
        return Path(fallback or sys.executable), None
    return None, (
        "MotoShop cannot start because the bundled Python runtime is missing "
        "(runtime\\Python\\python.exe). The MotoShop package is incomplete. "
        "Extract the full MotoShop ZIP again, or contact your supplier."
    )


def manage_command(python_executable, *arguments, app_dir=None):
    app_dir = Path(app_dir or APP_DIR)
    return [str(python_executable), str(app_dir / "manage.py"), *arguments]


def migrate_command(python_executable, app_dir=None):
    return manage_command(python_executable, "migrate", "--noinput", app_dir=app_dir)


def build_server_command(python_executable, port=DEFAULT_PORT, app_dir=None):
    """Command that starts Waitress on 127.0.0.1 (never Django runserver)."""
    app_dir = Path(app_dir or APP_DIR)
    return [
        str(python_executable),
        str(app_dir / "serve.py"),
        "--host",
        HOST,
        "--port",
        str(port),
    ]


def build_env(paths, base_env=None):
    env = os.environ.copy() if base_env is None else dict(base_env)
    env["MOTOSHOP_DATA_DIR"] = str(paths.data)
    env["DJANGO_SETTINGS_MODULE"] = "config.settings"
    env["DJANGO_DEBUG"] = "0"
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    # PDF reports use WeasyPrint with bundled Pango/GTK DLLs and fontconfig.
    gtk_bin = paths.root / "runtime" / "gtk" / "bin"
    fonts_conf = paths.root / "runtime" / "gtk" / "etc" / "fonts" / "fonts.conf"
    if gtk_bin.is_dir():
        entries = [
            entry
            for entry in env.get("WEASYPRINT_DLL_DIRECTORIES", "").split(";")
            if entry
        ]
        if str(gtk_bin) not in entries:
            entries.insert(0, str(gtk_bin))
        env["WEASYPRINT_DLL_DIRECTORIES"] = ";".join(entries)
    if fonts_conf.is_file() and not env.get("FONTCONFIG_FILE"):
        env["FONTCONFIG_FILE"] = str(fonts_conf)
    return env


def build_url(port):
    return f"http://{HOST}:{port}/"


def verify_dependencies(python_executable, app_dir, env=None, timeout=30):
    """Check that the selected Python has every required runtime package."""
    code = (
        "import django, waitress, whitenoise, sqlite3, tzdata, asgiref, sqlparse; "
        "print(django.get_version())"
    )
    try:
        result = subprocess.run(
            [str(python_executable), "-c", code],
            cwd=str(app_dir),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except Exception as exc:
        return False, str(exc)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip().splitlines()
        return False, detail[-1] if detail else "dependency check failed"
    return True, result.stdout.strip() or "ok"


def run_logged(args, cwd, env, log_path, label, timeout=300):
    """Run a command, write its output to the log, and report success."""
    command = [str(part) for part in args]
    log_line(log_path, f"START {label}: {' '.join(command)}")
    try:
        result = subprocess.run(
            command,
            cwd=str(cwd),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except Exception as exc:
        log_line(log_path, f"ERROR {label}: {exc}")
        return False, str(exc)
    output = ((result.stdout or "") + "\n" + (result.stderr or "")).strip()
    for line in output.splitlines()[-100:]:
        log_line(log_path, f"  {label}: {line}")
    log_line(log_path, f"END {label}: exit={result.returncode}")
    if result.returncode != 0:
        return False, output[-2000:] or f"exit code {result.returncode}"
    return True, output


# ---------------------------------------------------------------------------
# Ports and HTTP readiness
# ---------------------------------------------------------------------------


def is_port_available(host=HOST, port=DEFAULT_PORT):
    if not (1 <= int(port) <= 65535):
        return False
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.5)
        try:
            if probe.connect_ex((host, int(port))) == 0:
                return False
        except OSError:
            pass
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        try:
            probe.bind((host, int(port)))
        except OSError:
            return False
    return True


def is_motoshop_ready(host=HOST, port=DEFAULT_PORT, timeout=1.5, opener=None):
    """True only when /health/ answers 200 with the MotoShop marker."""
    url = f"http://{host}:{port}/health/"
    try:
        if opener is None:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(url, timeout=timeout) as response:
            body = response.read(128).decode("utf-8", "replace")
            return response.status == 200 and body.startswith(APP_NAME)
    except Exception:
        return False


def choose_port(preferred=DEFAULT_PORT, host=HOST, port_scan_limit=PORT_SCAN_LIMIT):
    """Return ``(port, already_running)`` or raise ``RuntimeError``.

    An occupied port with an unrelated program is skipped. A port that answers
    the MotoShop health check means MotoShop is already running.
    """
    try:
        preferred = int(preferred)
    except (TypeError, ValueError) as exc:
        raise RuntimeError(f"Invalid port: {preferred}") from exc
    if not (1 <= preferred <= 65535):
        raise RuntimeError(f"Invalid port: {preferred}")
    last = min(65535, preferred + max(0, int(port_scan_limit)))
    for port in range(preferred, last + 1):
        if is_port_available(host, port):
            return port, False
        if is_motoshop_ready(host, port, timeout=0.6):
            return port, True
    raise RuntimeError(
        f"No free local port was found between {preferred} and {last}. "
        "Close other programs that use these ports and try again."
    )


def wait_for_ready(
    host=HOST,
    port=DEFAULT_PORT,
    timeout=STARTUP_TIMEOUT,
    process=None,
    predicate=None,
    interval=0.25,
):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process is not None and process.poll() is not None:
            return False
        if is_motoshop_ready(host, port, timeout=1.0):
            if predicate is None or predicate():
                return True
        time.sleep(interval)
    return False


def wait_for_port(host=HOST, port=DEFAULT_PORT, timeout=20.0, predicate=None):
    """Wait until a TCP connection succeeds (kept for compatibility)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.5)
            try:
                sock.connect((host, port))
                if predicate is None or predicate():
                    return True
            except OSError:
                pass
        time.sleep(0.2)
    return False


# ---------------------------------------------------------------------------
# Running-instance state
# ---------------------------------------------------------------------------


def write_state(paths, port, pid):
    try:
        paths.data.mkdir(parents=True, exist_ok=True)
        payload = {
            "app": APP_NAME,
            "port": int(port),
            "pid": int(pid),
            "started": datetime.now().isoformat(timespec="seconds"),
        }
        paths.state_file.write_text(json.dumps(payload), encoding="utf-8")
    except OSError:
        pass


def read_state(paths):
    try:
        data = json.loads(paths.state_file.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except (OSError, ValueError):
        pass
    return None


def clear_state(paths):
    try:
        paths.state_file.unlink()
    except OSError:
        pass


def find_running_instance(paths):
    """Return the port of a running MotoShop server, or None."""
    state = read_state(paths)
    if state:
        try:
            port = int(state.get("port", 0))
        except (TypeError, ValueError):
            port = 0
        if 1 <= port <= 65535 and is_motoshop_ready(HOST, port, timeout=0.8):
            return port
    for port in range(DEFAULT_PORT, DEFAULT_PORT + PORT_SCAN_LIMIT + 1):
        if is_motoshop_ready(HOST, port, timeout=0.3):
            return port
    return None


# ---------------------------------------------------------------------------
# Process control
# ---------------------------------------------------------------------------


def _attach_job_object(process):
    """Ask Windows to kill the child when the launcher process ends."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class IoCounters(ctypes.Structure):
            _fields_ = [
                ("ReadOperationCount", ctypes.c_ulonglong),
                ("WriteOperationCount", ctypes.c_ulonglong),
                ("OtherOperationCount", ctypes.c_ulonglong),
                ("ReadTransferCount", ctypes.c_ulonglong),
                ("WriteTransferCount", ctypes.c_ulonglong),
                ("OtherTransferCount", ctypes.c_ulonglong),
            ]

        class BasicLimitInformation(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_longlong),
                ("PerJobUserTimeLimit", ctypes.c_longlong),
                ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD),
            ]

        class ExtendedLimitInformation(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", BasicLimitInformation),
                ("IoInfo", IoCounters),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        kernel32.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
        kernel32.SetInformationJobObject.argtypes = [
            wintypes.HANDLE,
            ctypes.c_int,
            wintypes.LPVOID,
            wintypes.DWORD,
        ]
        kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]

        job = kernel32.CreateJobObjectW(None, None)
        if not job:
            return None
        info = ExtendedLimitInformation()
        info.BasicLimitInformation.LimitFlags = 0x2000  # KILL_ON_JOB_CLOSE
        ok = kernel32.SetInformationJobObject(
            job,
            9,  # JobObjectExtendedLimitInformation
            ctypes.byref(info),
            ctypes.sizeof(info),
        )
        if not ok:
            kernel32.CloseHandle(job)
            return None
        child_handle = int(getattr(process, "_handle", 0))
        if not child_handle or not kernel32.AssignProcessToJobObject(job, child_handle):
            kernel32.CloseHandle(job)
            return None
        _JOB_HANDLES.append(job)
        return job
    except Exception:
        return None


def stop_process(process, timeout=5):
    """Stop the server process and wait for it, so no orphan keeps port open."""
    if process is None or process.poll() is not None:
        return
    try:
        process.terminate()
    except OSError:
        pass
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            process.kill()
        except OSError:
            pass
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass


# ---------------------------------------------------------------------------
# Restore mode
# ---------------------------------------------------------------------------


def _display(paths, path):
    try:
        return Path(path).resolve().relative_to(paths.root.resolve()).as_posix()
    except (ValueError, OSError):
        return str(path)


def run_restore(paths, backup_arg="", assume_yes=False, input_fn=None, log=print):
    """Restore a backup while MotoShop is stopped. Returns exit code."""
    input_fn = input_fn or input
    storage.ensure_data_dirs(paths.data)
    log_line(paths.launcher_log, "Restore requested.")

    running_port = find_running_instance(paths)
    if running_port:
        log(
            f"MotoShop is still running at {build_url(running_port)}. "
            "Close MotoShop first, then run the restore again."
        )
        log_line(paths.launcher_log, "Restore refused: server still running.")
        return 1

    lock = acquire_instance_lock()
    if lock is None:
        log("MotoShop is already running. Close MotoShop first, then run the restore again.")
        log_line(paths.launcher_log, "Restore refused: instance lock is held.")
        return 1
    try:
        backups = storage.list_backups(paths.backups)
        if not backups:
            log(f"No backups were found in {_display(paths, paths.backups)}.")
            return 1

        selected = None
        if backup_arg:
            candidate = Path(backup_arg)
            if not candidate.is_file():
                candidate = paths.backups / backup_arg
            if not candidate.is_file():
                log(f"The backup file was not found: {backup_arg}")
                return 1
            selected = candidate
        else:
            log("Available backups (newest first):")
            for index, item in enumerate(backups, start=1):
                stamp = datetime.fromtimestamp(item.stat().st_mtime).strftime(
                    "%Y-%m-%d %H:%M"
                )
                log(f"  {index}. {item.name}  ({stamp})")
            try:
                choice = input_fn("Enter the backup number to restore: ").strip()
            except (EOFError, KeyboardInterrupt):
                log("Restore cancelled.")
                return 1
            try:
                selected = backups[int(choice) - 1]
            except (ValueError, IndexError):
                log("That is not a valid backup number. Nothing was changed.")
                return 1

        if not assume_yes:
            try:
                answer = input_fn(
                    f"Restore '{selected.name}'? The current database will be "
                    "backed up first. Type YES to continue: "
                ).strip()
            except (EOFError, KeyboardInterrupt):
                log("Restore cancelled.")
                return 1
            if answer.upper() != "YES":
                log("Restore cancelled. Nothing was changed.")
                return 1

        result = storage.restore_database(
            selected,
            paths.database,
            paths.backups,
            safety_prefix="pre-restore",
        )
        log(f"Backup restored: {selected.name}")
        if result.get("safety_backup"):
            log(f"Previous database saved as: {Path(result['safety_backup']).name}")
        log("Start MotoShop again with launch_motoshop.bat.")
        log_line(paths.launcher_log, f"Restore complete from {selected.name}")
        return 0
    except Exception as exc:
        log(f"The backup could not be restored: {exc}")
        log("The current database was not deleted.")
        log_line(paths.launcher_log, f"Restore failed: {exc}")
        return 1
    finally:
        lock.release()


# ---------------------------------------------------------------------------
# Update mode
# ---------------------------------------------------------------------------


def run_update(paths, update_arg="", assume_yes=False, input_fn=None, log=print):
    """Apply an update package. Returns exit code."""
    input_fn = input_fn or input
    storage.ensure_data_dirs(paths.data)
    update_dir = Path(update_arg) if update_arg else paths.root / "update"
    log_line(paths.launcher_log, f"Update requested from {update_dir}.")

    running_port = find_running_instance(paths)
    if running_port:
        log(
            f"MotoShop is still running at {build_url(running_port)}. "
            "Close MotoShop first, then run the update again."
        )
        return 1
    lock = acquire_instance_lock()
    if lock is None:
        log("MotoShop is already running. Close it first, then run the update again.")
        return 1
    try:
        if not assume_yes:
            try:
                answer = input_fn(
                    "Update MotoShop now? A backup of your data will be made first. "
                    "Type YES to continue: "
                ).strip()
            except (EOFError, KeyboardInterrupt):
                log("Update cancelled.")
                return 1
            if answer.upper() != "YES":
                log("Update cancelled. Nothing was changed.")
                return 1

        python_exe, error = resolve_python(paths.root)
        if error:
            log(error)
            return 1
        result = updater.apply_update(
            paths.root,
            update_dir,
            python_executable=python_exe,
            log=lambda message: (log_line(paths.launcher_log, message), log(message)),
        )
        log(f"Update complete. Pre-update backup: {result.get('backup')}")
        log("Start MotoShop with launch_motoshop.bat.")
        log_line(paths.launcher_log, "Update complete.")
        return 0
    except Exception as exc:
        log(f"The update failed: {exc}")
        log("MotoShop kept your database. See the message above for details.")
        log_line(paths.launcher_log, f"Update failed: {exc}")
        return 1
    finally:
        lock.release()


# ---------------------------------------------------------------------------
# Main startup
# ---------------------------------------------------------------------------


def _startup_error(log, message):
    log(message)
    return 1


def main(argv=None):
    parser = argparse.ArgumentParser(description="Start MotoShop locally.")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument(
        "--restore",
        nargs="?",
        const="",
        default=None,
        metavar="BACKUP",
        help="restore a backup (MotoShop must be closed)",
    )
    parser.add_argument(
        "--update",
        nargs="?",
        const="",
        default=None,
        metavar="UPDATE_DIR",
        help="apply an update package from an update folder",
    )
    parser.add_argument("--yes", action="store_true", help="skip confirmation prompts")
    args = parser.parse_args(argv)

    paths = resolve_paths()
    rotate_log(paths.launcher_log)
    try:
        storage.ensure_data_dirs(paths.data)
    except Exception as exc:
        print(f"MotoShop cannot use its data folder: {exc}", file=sys.stderr)
        return 1

    if args.restore is not None:
        return run_restore(paths, args.restore, assume_yes=args.yes)
    if args.update is not None:
        return run_update(paths, args.update, assume_yes=args.yes)

    log = lambda message: (log_line(paths.launcher_log, message), print(message))  # noqa: E731

    python_exe, python_error = resolve_python(paths.root)
    if python_error:
        log(python_error)
        return 1
    if not (paths.app / "manage.py").is_file() or not (paths.app / "serve.py").is_file():
        log(
            "MotoShop cannot start: the application folder is incomplete "
            "(app\\manage.py or app\\serve.py is missing). Extract the full "
            "MotoShop ZIP again, or contact your supplier."
        )
        return 1

    lock = acquire_instance_lock()
    if lock is None:
        running_port = find_running_instance(paths)
        if running_port:
            url = build_url(running_port)
            log(f"{APP_NAME} is already running at {url}")
            if not args.no_browser:
                webbrowser.open(url)
            return 0
        log(
            f"{APP_NAME} is already starting or running in another window. "
            "Close the other MotoShop window first."
        )
        return 1

    process = None
    try:
        clear_state(paths)
        try:
            storage.load_or_create_secret_key(paths.data)
        except Exception as exc:
            log(f"MotoShop cannot prepare its data folder: {exc}")
            return 1

        env = build_env(paths)
        log(f"Starting {APP_NAME} with Python: {python_exe}")
        ok, detail = verify_dependencies(python_exe, paths.app, env=env)
        if not ok:
            log(
                "MotoShop is incomplete: a required Python package is missing "
                f"({detail}). Extract the full MotoShop ZIP again, or contact your supplier."
            )
            return 1

        # One-time safe copy of database/db.sqlite3 into data/db.sqlite3.
        try:
            legacy_result = storage.migrate_legacy_database(paths.root, paths.data)
            if legacy_result.get("migrated"):
                log(legacy_result["message"])
            elif legacy_result.get("message"):
                log_line(paths.launcher_log, legacy_result["message"])
        except Exception as exc:
            log(f"MotoShop could not copy the old database safely: {exc}")
            log("The application was not started. No data was deleted.")
            return 1

        ok, detail = run_logged(
            migrate_command(python_exe, paths.app),
            cwd=paths.app,
            env=env,
            log_path=paths.launcher_log,
            label="database migrations",
        )
        if not ok:
            log(
                "MotoShop could not update its database, so it was not started. "
                f"See {_display(paths, paths.launcher_log)} for details."
            )
            return 1

        try:
            port, already_running = choose_port(args.port)
        except RuntimeError as exc:
            log(str(exc))
            return 1
        if already_running:
            url = build_url(port)
            log(f"{APP_NAME} is already running at {url}")
            if not args.no_browser:
                webbrowser.open(url)
            return 0

        rotate_log(paths.server_log)
        url = build_url(port)
        log_line(paths.launcher_log, f"Starting Waitress at {url}")
        with open(paths.server_log, "ab", buffering=0) as server_output:
            header = (
                f"\n=== {APP_NAME} server start {datetime.now():%Y-%m-%d %H:%M:%S} "
                f"(port {port}) ===\n"
            ).encode("utf-8")
            try:
                server_output.write(header)
            except OSError:
                pass
            try:
                process = subprocess.Popen(
                    build_server_command(python_exe, port, paths.app),
                    cwd=str(paths.app),
                    env=env,
                    stdout=server_output,
                    stderr=subprocess.STDOUT,
                )
            except Exception as exc:
                log(f"MotoShop could not start the local server: {exc}")
                log_line(paths.launcher_log, f"Popen failed: {exc}")
                return 1
            _attach_job_object(process)

            if not wait_for_ready(HOST, port, STARTUP_TIMEOUT, process=process):
                tail = read_log_tail(paths.server_log)
                log_line(paths.launcher_log, f"Server did not become ready. Tail:\n{tail}")
                log(
                    "MotoShop did not start in time. "
                    f"See {_display(paths, paths.server_log)} for details."
                )
                return 1

            write_state(paths, port, process.pid)
            log_line(paths.launcher_log, f"Server ready at {url} (pid {process.pid})")
            print(f"{APP_NAME} is running at {url}")
            print("Keep this window open while MotoShop is in use.")
            print("Close this window or press Ctrl+C to stop MotoShop.")
            if not args.no_browser:
                webbrowser.open(url)

            try:
                return_code = process.wait()
            except KeyboardInterrupt:
                print("Stopping MotoShop...")
                log_line(paths.launcher_log, "Stop requested with Ctrl+C.")
                return_code = 0

            if return_code != 0:
                tail = read_log_tail(paths.server_log)
                log_line(paths.launcher_log, f"Server stopped with code {return_code}. Tail:\n{tail}")
                print(
                    "MotoShop stopped unexpectedly. "
                    f"See {_display(paths, paths.server_log)} for details."
                )
                return 1
            return 0
    except KeyboardInterrupt:
        print("Stopping MotoShop...")
        return 0
    finally:
        clear_state(paths)
        stop_process(process)
        lock.release()


if __name__ == "__main__":
    raise SystemExit(main())
