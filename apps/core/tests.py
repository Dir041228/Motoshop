"""Smoke tests for the initial frontend scaffold.

These tests protect the navigation, template rendering and static asset
wiring. They do not test any business logic (none exists yet).
"""

import re
from pathlib import Path

from django.conf import settings
from django.contrib.staticfiles import finders
from django.test import SimpleTestCase, TestCase
from django.urls import reverse


class PageRoutingTests(SimpleTestCase):
    """Every module must be reachable under its own URL and render its page."""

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
            self.assertContains(response, f'href="{expected_path}"')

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
