"""Start MotoShop with the Waitress WSGI server on the local computer only.

Usage (normally started by launcher.py, not by the user):

    python app/serve.py --host 127.0.0.1 --port 8000

Waitress is a production WSGI server: it does not use Django's development
server and it does not need administrator rights. The server always binds to
127.0.0.1 so other computers on the local network cannot connect.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys

HOST = "127.0.0.1"
DEFAULT_PORT = 8000
DEFAULT_THREADS = 8


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Run MotoShop with Waitress.")
    parser.add_argument("--host", default=HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--threads", type=int, default=DEFAULT_THREADS)
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if args.host != HOST:
        print(
            "MotoShop only listens on 127.0.0.1 (this computer). "
            f"The requested host {args.host!r} is not allowed.",
            file=sys.stderr,
        )
        return 2
    if not (1 <= args.port <= 65535):
        print(f"Invalid port: {args.port}", file=sys.stderr)
        return 2

    logging.basicConfig(
        level=logging.INFO,
        stream=sys.stderr,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    # Production defaults for the packaged server (overridable for debugging).
    os.environ.setdefault("DJANGO_DEBUG", "0")

    try:
        from waitress import serve
        from config.wsgi import application
    except Exception as exc:  # pragma: no cover - depends on runtime packages
        print(f"MotoShop could not load its server or Django: {exc}", file=sys.stderr)
        return 1

    # A fresh server start means a fresh login. Old browser cookies from a
    # previous session can no longer be used after closing/restarting.
    try:
        from apps.core.session_guard import clear_all_sessions

        cleared = clear_all_sessions()
        logging.getLogger("motoshop").info(
            "Cleared %s previous session(s) on startup.", cleared
        )
    except Exception as exc:  # pragma: no cover - first run before migrate
        logging.getLogger("motoshop").warning(
            "Could not clear previous sessions on startup: %s", exc
        )

    logging.getLogger("motoshop").info(
        "Starting Waitress on http://%s:%s (threads=%s)", HOST, args.port, args.threads
    )
    try:
        serve(
            application,
            host=HOST,
            port=args.port,
            threads=args.threads,
            ident="MotoShop",
            url_scheme="http",
            clear_untrusted_proxy_headers=True,
            channel_timeout=120,
            max_request_body_size=32 * 1024 * 1024,
        )
    except KeyboardInterrupt:
        logging.getLogger("motoshop").info("MotoShop server stopped.")
        return 0
    except OSError as exc:
        logging.getLogger("motoshop").error("Server could not bind: %s", exc)
        print(f"MotoShop could not start the local server: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
