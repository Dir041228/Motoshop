"""One-click local launcher for MotoShop.

Starts the local Django server on 127.0.0.1, waits until it answers, then opens
the shop in the default browser. Nothing here needs an internet connection.

Run it directly (``python launcher.py``) or double-click ``launch_motoshop.bat``.
"""

import argparse
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
HOST = "127.0.0.1"
DEFAULT_PORT = 8000


def manage_path(manage_py=None):
    return str(manage_py or BASE_DIR / "manage.py")


def migrate_command(python_executable, manage_py=None):
    return [python_executable, manage_path(manage_py), "migrate", "--noinput"]


def build_server_command(python_executable, port=DEFAULT_PORT, manage_py=None):
    return [
        python_executable,
        manage_path(manage_py),
        "runserver",
        f"{HOST}:{port}",
        "--noreload",
    ]


def wait_for_port(host=HOST, port=DEFAULT_PORT, timeout=20.0, predicate=None):
    """Wait until a TCP connection succeeds (and ``predicate()`` is true)."""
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


def main(argv=None):
    parser = argparse.ArgumentParser(description="Start MotoShop locally.")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(argv)

    python_executable = sys.executable

    # Apply new database migrations before starting the server.
    subprocess.run(
        migrate_command(python_executable),
        cwd=str(BASE_DIR),
        check=False,
    )

    process = subprocess.Popen(
        build_server_command(python_executable, args.port),
        cwd=str(BASE_DIR),
    )
    url = f"http://{HOST}:{args.port}/"
    try:
        if wait_for_port(HOST, args.port, timeout=20.0):
            if not args.no_browser:
                webbrowser.open(url)
            print(f"MotoShop is running at {url}")
            print("Keep this window open while the shop is in use. Press Ctrl+C to stop.")
        else:
            print("The local server did not start in time.")
            return 1
        process.wait()
    except KeyboardInterrupt:
        print("Stopping MotoShop...")
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
