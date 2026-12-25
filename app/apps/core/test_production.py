"""Production configuration tests (DEBUG=False, static files, health check)."""

import io
import tempfile
from pathlib import Path

from django.conf import settings
from django.core.handlers.wsgi import WSGIHandler
from django.core.management import call_command
from django.test import SimpleTestCase, override_settings

from apps.core import storage


class ProductionSettingsTests(SimpleTestCase):
    def test_debug_is_off_by_default(self):
        self.assertFalse(settings.DEBUG)

    def test_secret_key_is_persistent_valid_and_not_the_dev_key(self):
        self.assertGreaterEqual(len(settings.SECRET_KEY), 50)
        self.assertNotIn("insecure", settings.SECRET_KEY.lower())
        self.assertTrue(Path(settings.SECRET_KEY_FILE).is_file())
        if not (__import__("os").environ.get("DJANGO_SECRET_KEY") or "").strip():
            stored = Path(settings.SECRET_KEY_FILE).read_text(encoding="utf-8").strip()
            self.assertEqual(stored, settings.SECRET_KEY)
            self.assertEqual(storage.load_or_create_secret_key(settings.DATA_DIR), stored)

    def test_data_locations_are_outside_app_folder(self):
        self.assertTrue(str(settings.DATA_DIR).endswith("data"))
        self.assertEqual(Path(settings.DATABASE_PATH).parent, Path(settings.DATA_DIR))
        self.assertEqual(Path(settings.BACKUP_DIR), Path(settings.DATA_DIR) / "backups")
        self.assertEqual(Path(settings.LOG_DIR), Path(settings.DATA_DIR) / "logs")
        self.assertNotIn(Path(settings.BASE_DIR), Path(settings.DATABASE_PATH).parents)

    def test_whitenoise_and_localhost_settings(self):
        self.assertEqual(settings.MIDDLEWARE[0], "django.middleware.security.SecurityMiddleware")
        self.assertEqual(settings.MIDDLEWARE[1], "whitenoise.middleware.WhiteNoiseMiddleware")
        self.assertIn("whitenoise", settings.STORAGES["staticfiles"]["BACKEND"])
        self.assertEqual(settings.TIME_ZONE, "Asia/Manila")
        for host in ("127.0.0.1", "localhost"):
            self.assertIn(host, settings.ALLOWED_HOSTS)
        # HTTP localhost deployment: HTTPS redirect and secure-only cookies stay off.
        self.assertFalse(settings.SECURE_SSL_REDIRECT)
        self.assertFalse(settings.SESSION_COOKIE_SECURE)
        self.assertFalse(settings.CSRF_COOKIE_SECURE)
        self.assertTrue(settings.SESSION_COOKIE_HTTPONLY)
        self.assertTrue(settings.SESSION_EXPIRE_AT_BROWSER_CLOSE)

    def test_logging_writes_under_data_logs(self):
        handlers = settings.LOGGING["handlers"]
        self.assertIn("file", handlers)
        log_file = Path(handlers["file"]["filename"])
        self.assertEqual(log_file.parent, Path(settings.LOG_DIR))
        self.assertEqual(log_file.name, "motoshop.log")

    def test_health_endpoint_identifies_motoshop_without_cache(self):
        response = self.client.get("/health/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/plain", response["Content-Type"])
        self.assertTrue(response.content.decode("utf-8").startswith("MotoShop"))
        self.assertIn("no-store", response["Cache-Control"])
        self.assertIn("X-MotoShop", response)
        self.assertEqual(self.client.get("/no-such-page/").status_code, 404)


class ProductionStaticServingTests(SimpleTestCase):
    """WhiteNoise must serve collected static files with DEBUG=False."""

    def wsgi_get(self, application, path):
        environ = {
            "REQUEST_METHOD": "GET",
            "SCRIPT_NAME": "",
            "PATH_INFO": path,
            "QUERY_STRING": "",
            "SERVER_NAME": "127.0.0.1",
            "SERVER_PORT": "8000",
            "SERVER_PROTOCOL": "HTTP/1.1",
            "HTTP_HOST": "127.0.0.1:8000",
            "REMOTE_ADDR": "127.0.0.1",
            "wsgi.version": (1, 0),
            "wsgi.url_scheme": "http",
            "wsgi.input": io.BytesIO(b""),
            "wsgi.errors": io.StringIO(),
            "wsgi.multithread": False,
            "wsgi.multiprocess": False,
            "wsgi.run_once": False,
        }
        captured = {}

        def start_response(status, headers, exc_info=None):
            captured["status"] = status
            captured["headers"] = headers
            return lambda data: None

        body = b"".join(application(environ, start_response))
        return captured["status"], dict(captured["headers"]), body

    def test_static_css_js_icons_and_favicon_return_200_with_debug_false(self):
        with tempfile.TemporaryDirectory() as tmp, override_settings(
            STATIC_ROOT=Path(tmp), DEBUG=False
        ):
            call_command("collectstatic", interactive=False, verbosity=0)
            application = WSGIHandler()
            checks = [
                "/static/css/output.css",
                "/static/js/main.js",
                "/static/images/favicon.svg",
                "/static/icons/wallet.svg",
            ]
            for path in checks:
                with self.subTest(path=path):
                    status, headers, body = self.wsgi_get(application, path)
                    self.assertTrue(status.startswith("200"), f"{path}: {status}")
                    self.assertGreater(len(body), 0)
                    content_type = headers.get("Content-Type", "")
                    self.assertTrue(content_type, f"{path}: no Content-Type")

    def test_templates_do_not_reference_external_assets(self):
        templates_dir = Path(settings.BASE_DIR) / "templates"
        for path in templates_dir.rglob("*.html"):
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("cdn.", text, path.name)
            self.assertNotIn("https://fonts.", text, path.name)
