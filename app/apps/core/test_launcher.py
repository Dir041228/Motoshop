"""Tests for the portable launcher, port handling, readiness and restore tool."""

import contextlib
import importlib.util
import io
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.test import SimpleTestCase

from apps.core import storage
from apps.core.instance_lock import acquire_instance_lock, is_instance_running


def load_launcher():
    path = Path(settings.PROJECT_ROOT) / "launcher.py"
    spec = importlib.util.spec_from_file_location("motoshop_launcher", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["motoshop_launcher"] = module
    spec.loader.exec_module(module)
    return module


class FakeHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = self.server.response_body.encode("utf-8")
        self.send_response(self.server.status_code)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return


def start_http_server(body="MotoShop 1.0.0", status=200):
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeHandler)
    server.response_body = body
    server.status_code = status
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def stop_http_server(server, thread):
    server.shutdown()
    server.server_close()
    thread.join(timeout=3)


def make_motoshop_db(path, marker="saved"):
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


class BatchFileTests(SimpleTestCase):
    def setUp(self):
        self.root = Path(settings.PROJECT_ROOT)

    def test_batch_files_exist_and_have_expected_modes(self):
        launch = (self.root / "launch_motoshop.bat").read_text(encoding="ascii")
        restore = (self.root / "restore_backup.bat").read_text(encoding="ascii")
        update = (self.root / "update_motoshop.bat").read_text(encoding="ascii")
        self.assertIn("launcher.py", launch)
        self.assertIn("--restore", restore)
        self.assertIn("--update", update)

    def test_batch_prefers_bundled_runtime_and_has_clear_error(self):
        text = (self.root / "launch_motoshop.bat").read_text(encoding="ascii")
        runtime_index = text.index(r"runtime\Python\python.exe")
        venv_index = text.index(r"venv\Scripts\python.exe")
        dev_index = text.index('"DEVELOPMENT"')
        self.assertLess(runtime_index, venv_index)
        self.assertLess(venv_index, dev_index)
        self.assertIn("package is incomplete", text)
        self.assertIn("pause", text.lower())

    def test_package_runtime_missing_does_not_silently_use_system_python(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            launcher = load_launcher()
            self.assertTrue(launcher.is_development_checkout(self.root))
            self.assertFalse(launcher.is_development_checkout(root))
            python_exe, error = launcher.resolve_python(root, fallback=sys.executable)
            self.assertIsNone(python_exe)
            self.assertIn("incomplete", error.lower())
            self.assertIn("runtime", error.lower())

    def test_bundled_python_is_selected_over_development_python(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Moto Shop (Test)"
            (root / "runtime" / "Python").mkdir(parents=True)
            bundled = root / "runtime" / "Python" / "python.exe"
            bundled.write_bytes(b"exe")
            (root / "DEVELOPMENT").write_text("dev", encoding="utf-8")
            launcher = load_launcher()
            python_exe, error = launcher.resolve_python(root, fallback=sys.executable)
            self.assertIsNone(error)
            self.assertEqual(python_exe, bundled)

    def test_development_checkout_may_use_local_python(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "DEVELOPMENT").write_text("dev", encoding="utf-8")
            launcher = load_launcher()
            python_exe, error = launcher.resolve_python(root, fallback=sys.executable)
            self.assertIsNone(error)
            self.assertEqual(python_exe, Path(sys.executable))


class PathsAndPortsTests(SimpleTestCase):
    def test_paths_and_data_work_with_spaces_and_parentheses(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Moto Shop (Copy 2)"
            launcher = load_launcher()
            paths = launcher.resolve_paths(root, environ={})
            self.assertEqual(paths.data, root.resolve() / "data")
            self.assertEqual(paths.runtime_python, root.resolve() / "runtime" / "Python" / "python.exe")
            storage.ensure_data_dirs(paths.data)
            db = make_motoshop_db(paths.database, "space-data")
            backup = storage.create_backup(
                paths.backups, source_path=db, validate_tables=storage.REQUIRED_APP_TABLES
            )
            self.assertTrue(backup.is_file())
            command = launcher.build_server_command(sys.executable, 8123, paths.app)
            self.assertIn(str(paths.app / "serve.py"), command)
            self.assertIn("MOTOSHOP_DATA_DIR", launcher.build_env(paths, {}))
            self.assertEqual(launcher.build_env(paths, {})["MOTOSHOP_DATA_DIR"], str(paths.data))

    def test_data_dir_environment_variable_is_used_everywhere(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "MotoShop"
            custom = Path(tmp) / "Shared Data (Backup Drive)"
            launcher = load_launcher()
            paths = launcher.resolve_paths(root, environ={"MOTOSHOP_DATA_DIR": str(custom)})
            self.assertEqual(paths.data, custom.resolve())
            self.assertEqual(paths.database, custom.resolve() / "db.sqlite3")
            self.assertEqual(paths.backups, custom.resolve() / "backups")
            self.assertEqual(paths.logs, custom.resolve() / "logs")

    def test_unrelated_program_on_port_is_not_treated_as_motoshop(self):
        server, thread = start_http_server(body="Another Program", status=200)
        try:
            port = server.server_address[1]
            launcher = load_launcher()
            self.assertFalse(launcher.is_motoshop_ready("127.0.0.1", port, timeout=1))
            chosen, already_running = launcher.choose_port(port, port_scan_limit=20)
            self.assertFalse(already_running)
            self.assertNotEqual(chosen, port)
        finally:
            stop_http_server(server, thread)

    def test_motoshop_health_check_detects_running_instance(self):
        server, thread = start_http_server(body="MotoShop 1.0.0\n", status=200)
        try:
            port = server.server_address[1]
            launcher = load_launcher()
            self.assertTrue(launcher.is_motoshop_ready("127.0.0.1", port, timeout=1))
            chosen, already_running = launcher.choose_port(port, port_scan_limit=0)
            self.assertEqual(chosen, port)
            self.assertTrue(already_running)
            self.assertTrue(
                launcher.wait_for_ready("127.0.0.1", port, timeout=2, interval=0.05)
            )
        finally:
            stop_http_server(server, thread)

    def test_occupied_port_by_other_app_gets_alternative_port(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(("127.0.0.1", 0))
        sock.listen(1)
        port = sock.getsockname()[1]
        try:
            launcher = load_launcher()
            chosen, already_running = launcher.choose_port(port, port_scan_limit=25)
            self.assertFalse(already_running)
            self.assertNotEqual(chosen, port)
            self.assertTrue(launcher.is_port_available("127.0.0.1", chosen))
        finally:
            sock.close()

    def test_tcp_only_response_is_not_ready_and_exited_server_stops_wait(self):
        server, thread = start_http_server(body="Not MotoShop", status=200)
        try:
            port = server.server_address[1]
            launcher = load_launcher()
            self.assertFalse(
                launcher.wait_for_ready("127.0.0.1", port, timeout=0.4, interval=0.05)
            )
        finally:
            stop_http_server(server, thread)

        class Exited:
            def poll(self):
                return 1

        self.assertFalse(
            load_launcher().wait_for_ready("127.0.0.1", port, timeout=5, process=Exited())
        )


class SingleInstanceTests(SimpleTestCase):
    def test_second_instance_is_detected_and_released_lock_allows_restart(self):
        lock = acquire_instance_lock()
        self.assertIsNotNone(lock)
        try:
            self.assertTrue(is_instance_running())
            self.assertIsNone(acquire_instance_lock())
        finally:
            lock.release()
        self.assertFalse(is_instance_running())
        again = acquire_instance_lock()
        self.assertIsNotNone(again)
        again.release()


class FakeLock:
    def __init__(self):
        self.released = False

    def release(self):
        self.released = True


class FakeProcess:
    def __init__(self, returncode=0):
        self.pid = 4242
        self._returncode = None
        self.final_returncode = returncode
        self.terminated = False
        self.killed = False

    def poll(self):
        return self._returncode

    def wait(self, timeout=None):
        self._returncode = self.final_returncode
        return self._returncode

    def terminate(self):
        self.terminated = True
        self._returncode = self.final_returncode

    def kill(self):
        self.killed = True
        self._returncode = -9


class HangingProcess(FakeProcess):
    def __init__(self):
        super().__init__()
        self.waits = 0
        self._returncode = None

    def wait(self, timeout=None):
        self.waits += 1
        if self.waits == 1:
            raise subprocess.TimeoutExpired(cmd="serve.py", timeout=timeout or 1)
        return 0


class LauncherMainTests(SimpleTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "Moto Shop (Startup)"
        (self.root / "app").mkdir(parents=True)
        (self.root / "app" / "manage.py").write_text("# manage\n", encoding="utf-8")
        (self.root / "app" / "serve.py").write_text("# serve\n", encoding="utf-8")
        self.launcher = load_launcher()
        self.paths = self.launcher.resolve_paths(self.root, environ={})
        self.logs = []

    def tearDown(self):
        self.temp.cleanup()

    def run_main(self, argv, **patches):
        defaults = [
            mock.patch.object(self.launcher, "resolve_paths", return_value=self.paths),
            mock.patch.object(self.launcher, "resolve_python", return_value=(Path(sys.executable), None)),
            mock.patch.object(self.launcher.storage, "ensure_data_dirs", return_value={}),
            mock.patch.object(self.launcher.storage, "load_or_create_secret_key", return_value="k" * 60),
            mock.patch.object(self.launcher.storage, "migrate_legacy_database", return_value={"migrated": False, "message": ""}),
            mock.patch.object(self.launcher, "verify_dependencies", return_value=(True, "6.1.4")),
        ]
        stack = [patcher.__enter__() for patcher in defaults]
        extra = []
        for name, value in patches.items():
            patcher = mock.patch.object(self.launcher, name, value)
            extra.append(patcher)
            patcher.__enter__()
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                return self.launcher.main(argv)
        finally:
            for patcher in reversed(extra):
                patcher.__exit__(None, None, None)
            for patcher in reversed(defaults):
                patcher.__exit__(None, None, None)

    def test_migration_failure_stops_server_startup(self):
        lock = FakeLock()
        popen = mock.MagicMock()
        with mock.patch.object(self.launcher, "acquire_instance_lock", return_value=lock), \
                mock.patch.object(self.launcher, "run_logged", return_value=(False, "migration boom")), \
                mock.patch.object(self.launcher.subprocess, "Popen", popen):
            result = self.run_main(["--no-browser"])
        self.assertEqual(result, 1)
        popen.assert_not_called()
        self.assertTrue(lock.released)

    def test_success_opens_browser_on_actual_selected_port(self):
        lock = FakeLock()
        process = FakeProcess(returncode=0)
        popen = mock.MagicMock(return_value=process)
        with mock.patch.object(self.launcher, "acquire_instance_lock", return_value=lock), \
                mock.patch.object(self.launcher, "run_logged", return_value=(True, "")), \
                mock.patch.object(self.launcher, "choose_port", return_value=(8123, False)), \
                mock.patch.object(self.launcher, "wait_for_ready", return_value=True), \
                mock.patch.object(self.launcher.subprocess, "Popen", popen), \
                mock.patch.object(self.launcher.webbrowser, "open") as browser_open:
            result = self.run_main([])
        self.assertEqual(result, 0)
        browser_open.assert_called_once_with("http://127.0.0.1:8123/")
        popen.assert_called_once()
        self.assertTrue(lock.released)
        self.assertFalse(self.paths.state_file.exists())

    def test_already_running_instance_opens_browser_without_new_server(self):
        popen = mock.MagicMock()
        with mock.patch.object(self.launcher, "acquire_instance_lock", return_value=None), \
                mock.patch.object(self.launcher, "find_running_instance", return_value=8099), \
                mock.patch.object(self.launcher.subprocess, "Popen", popen), \
                mock.patch.object(self.launcher.webbrowser, "open") as browser_open:
            result = self.run_main([])
        self.assertEqual(result, 0)
        browser_open.assert_called_once_with("http://127.0.0.1:8099/")
        popen.assert_not_called()

    def test_no_browser_flag_does_not_open_browser(self):
        lock = FakeLock()
        process = FakeProcess(returncode=0)
        with mock.patch.object(self.launcher, "acquire_instance_lock", return_value=lock), \
                mock.patch.object(self.launcher, "run_logged", return_value=(True, "")), \
                mock.patch.object(self.launcher, "choose_port", return_value=(8124, False)), \
                mock.patch.object(self.launcher, "wait_for_ready", return_value=True), \
                mock.patch.object(self.launcher.subprocess, "Popen", return_value=process), \
                mock.patch.object(self.launcher.webbrowser, "open") as browser_open:
            result = self.run_main(["--no-browser"])
        self.assertEqual(result, 0)
        browser_open.assert_not_called()

    def test_shutdown_kills_process_that_does_not_stop_cleanly(self):
        process = HangingProcess()
        self.launcher.stop_process(process, timeout=1)
        self.assertTrue(process.terminated)
        self.assertTrue(process.killed)


class RestoreToolTests(SimpleTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "Moto Shop (Restore)"
        self.launcher = load_launcher()
        self.paths = self.launcher.resolve_paths(self.root, environ={})
        storage.ensure_data_dirs(self.paths.data)
        self.db = make_motoshop_db(self.paths.database, "before")
        self.backup = storage.create_backup(
            self.paths.backups, source_path=self.db, validate_tables=storage.REQUIRED_APP_TABLES
        )
        make_motoshop_db(self.db, "after")

    def tearDown(self):
        self.temp.cleanup()

    def test_restore_tool_restores_selected_backup_with_safety_copy(self):
        lock = FakeLock()
        logs = []
        with mock.patch.object(self.launcher, "find_running_instance", return_value=None), \
                mock.patch.object(self.launcher, "acquire_instance_lock", return_value=lock):
            result = self.launcher.run_restore(
                self.paths, backup_arg=str(self.backup), assume_yes=True, log=logs.append
            )
        self.assertEqual(result, 0)
        self.assertEqual(read_marker(self.db), "before")
        self.assertEqual(len(list(self.paths.backups.glob("pre-restore-*.sqlite3"))), 1)
        self.assertTrue(lock.released)
        self.assertTrue(any("restored" in line.lower() for line in logs))

    def test_restore_tool_refuses_when_server_is_running(self):
        logs = []
        with mock.patch.object(self.launcher, "find_running_instance", return_value=8000):
            result = self.launcher.run_restore(
                self.paths, backup_arg=str(self.backup), assume_yes=True, log=logs.append
            )
        self.assertEqual(result, 1)
        self.assertEqual(read_marker(self.db), "after")
        self.assertTrue(any("close motoshop" in line.lower() for line in logs))
