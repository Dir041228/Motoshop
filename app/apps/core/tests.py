"""Smoke tests for the initial frontend scaffold.

These tests protect the navigation, template rendering and static asset
wiring. They do not test any business logic (none exists yet).
"""

import re
import sys
from pathlib import Path

import importlib.util
import socket

from django.conf import settings
from django.contrib.staticfiles import finders
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from apps.core.formatting import format_money
from apps.core.testutils import login_as


class PageRoutingTests(TestCase):
    """Every module must be reachable under its own URL and render its page."""

    def setUp(self):
        login_as(self.client, "admin")

    pages = [
        ("dashboard:index", "/", "dashboard/index.html", "Dashboard"),
        ("inventory:index", "/inventory/", "inventory/index.html", "Inventory"),
        ("cashier:index", "/cashier/", "cashier/index.html", "Cashier / POS"),
        ("sales:index", "/sales/", "sales/index.html", "Sales History"),
        ("reports:index", "/reports/", "reports/index.html", "Reports"),
        ("settings:index", "/settings/", "shop_settings/index.html", "Settings"),
    ]

    def test_pages_render_with_base_layout(self):
        for url_name, expected_path, template, heading in self.pages:
            with self.subTest(url_name=url_name):
                self.assertEqual(reverse(url_name), expected_path)
                response = self.client.get(expected_path)
                self.assertEqual(response.status_code, 200)
                self.assertTemplateUsed(response, "base.html")
                self.assertTemplateUsed(response, template)
                self.assertTemplateUsed(response, "components/sidebar.html")
                self.assertTemplateUsed(response, "components/topbar.html")
                self.assertContains(response, heading)

    def test_sidebar_links_all_modules(self):
        response = self.client.get("/")
        for url_name, expected_path, _template, _heading in self.pages:
            if url_name == "cashier:index":
                # POS belongs only on the cashier's dashboard, never the admin's.
                self.assertNotContains(response, f'href="{expected_path}"')
                continue
            self.assertContains(response, f'href="{expected_path}"')

    def test_pos_only_visible_to_cashier(self):
        login_as(self.client, "cashier")
        self.assertContains(self.client.get("/"), 'href="/cashier/"')
        self.assertContains(self.client.get("/sales/"), 'href="/cashier/"')

        admin_client = self.client_class()
        login_as(admin_client, "admin")
        for url in ["/", "/inventory/", "/sales/", "/reports/", "/users/", "/settings/"]:
            with self.subTest(url=url):
                self.assertNotContains(admin_client.get(url), 'href="/cashier/"')

    def test_filter_query_strings_are_accepted(self):
        urls = [
            "/inventory/?q=brake&category=parts&status=low_stock",
            "/cashier/?q=oil",
            "/sales/?q=TX&period=today&status=paid",
            "/reports/?period=year",
        ]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)


class StaticAssetTests(TestCase):
    """The compiled Tailwind stylesheet and local JS must exist on disk."""

    def setUp(self):
        login_as(self.client, "admin")

    def test_compiled_assets_exist(self):
        for asset in ["css/output.css", "js/main.js", "images/favicon.svg"]:
            with self.subTest(asset=asset):
                self.assertIsNotNone(
                    finders.find(asset),
                    f"Missing static asset {asset!r}. Run `npm run build:css` if it is output.css.",
                )

    def test_templates_use_local_assets_only(self):
        response = self.client.get("/")
        self.assertContains(response, "/static/css/output.css")
        self.assertContains(response, "/static/js/main.js")
        self.assertNotContains(response, "cdn.")
        self.assertNotContains(response, "https://fonts.")


class IconLibraryTests(SimpleTestCase):
    """Icons are SVG files in static/icons/ inlined by the {% icon %} tag."""

    def test_icon_folder_contains_svg_files(self):
        from apps.core.templatetags.ui_tags import ICON_DIR

        names = {path.stem for path in ICON_DIR.glob("*.svg")}
        self.assertGreaterEqual(len(names), 60)
        self.assertTrue({"gauge", "wallet", "shopping-cart", "settings"} <= names)
        self.assertTrue((ICON_DIR / "LICENSE-lucide.txt").is_file())

    def test_icon_tag_inlines_known_icon_and_ignores_unknown(self):
        from apps.core.templatetags.ui_tags import icon

        rendered = icon("wallet", "h-5 w-5 text-brand-600")
        self.assertIn("<svg", rendered)
        self.assertIn('class="h-5 w-5 text-brand-600"', rendered)
        self.assertIn('stroke="currentColor"', rendered)
        self.assertIn("<path", rendered)
        # Unknown names and path traversal attempts render nothing.
        self.assertEqual(icon("does-not-exist"), "")
        self.assertEqual(icon("../../manage"), "")

    def test_every_referenced_icon_has_a_file(self):
        from apps.core.templatetags.ui_tags import ICON_DIR

        available = {path.stem for path in ICON_DIR.glob("*.svg")}
        root = Path(settings.BASE_DIR)
        referenced = {}

        def note(name, source):
            referenced.setdefault(name, set()).add(source)

        templates = list((root / "templates").rglob("*.html")) + list(
            (root / "apps").rglob("*.html")
        )
        for path in templates:
            text = path.read_text(encoding="utf-8")
            for name in re.findall(r'{%\s*icon\s+"([a-z0-9-]+)"', text):
                note(name, path.name)
            for name in re.findall(r'\bicon="([a-z0-9-]+)"', text):
                note(name, path.name)
        for path in (root / "apps").rglob("views.py"):
            text = path.read_text(encoding="utf-8")
            for name in re.findall(r'"(?:icon|payment_icon)":\s*"([a-z0-9-]+)"', text):
                note(name, path.name)

        missing = {
            name: sorted(sources)
            for name, sources in referenced.items()
            if name not in available
        }
        self.assertEqual(missing, {}, f"Icons missing from static/icons: {missing}")
        self.assertGreater(len(referenced), 30)


def _load_launcher():
    path = Path(settings.PROJECT_ROOT) / "launcher.py"
    spec = importlib.util.spec_from_file_location("motoshop_launcher", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["motoshop_launcher"] = module
    spec.loader.exec_module(module)
    return module


class LauncherTests(SimpleTestCase):
    """The offline desktop launcher files and helpers."""

    def test_launcher_files_exist(self):
        root = Path(settings.PROJECT_ROOT)
        self.assertTrue((root / "launcher.py").is_file())
        bat = root / "launch_motoshop.bat"
        self.assertTrue(bat.is_file())
        self.assertIn("launcher.py", bat.read_text(encoding="utf-8"))

    def test_server_command_starts_waitress_on_loopback_only(self):
        launcher = _load_launcher()
        app_dir = Path(settings.BASE_DIR)
        command = launcher.build_server_command("python", 8001, app_dir=app_dir)
        self.assertEqual(command[0], "python")
        self.assertTrue(command[1].endswith("serve.py"))
        self.assertNotIn("runserver", command)
        self.assertIn("--host", command)
        self.assertIn("127.0.0.1", command)
        self.assertIn("--port", command)
        self.assertIn("8001", command)
        migrate = launcher.migrate_command("python", app_dir=app_dir)
        self.assertTrue(migrate[1].endswith("manage.py"))
        self.assertIn("migrate", migrate)
        self.assertIn("--noinput", migrate)

    def test_wait_for_port_detects_listening_socket(self):
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        port = server.getsockname()[1]
        try:
            self.assertTrue(
                _load_launcher().wait_for_port("127.0.0.1", port, timeout=2.0)
            )
        finally:
            server.close()

    def test_wait_for_port_times_out_when_nothing_listens(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        self.assertFalse(
            _load_launcher().wait_for_port("127.0.0.1", port, timeout=0.4)
        )
