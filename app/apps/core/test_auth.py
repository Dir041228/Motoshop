"""Tests for the fixed staff accounts, login page and role split."""

from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .roles import ensure_fixed_users
from .session_guard import clear_all_sessions
from .testutils import login_as

ALL_PAGES = [
    "/",
    "/inventory/",
    "/cashier/",
    "/sales/",
    "/reports/",
    "/settings/",
    "/users/",
]


class FixedAccountTests(TestCase):
    def test_fixed_accounts_exist_with_roles(self):
        ensure_fixed_users()
        user_model = get_user_model()
        admin = user_model.objects.get(username="admin")
        cashier = user_model.objects.get(username="cashier")

        self.assertTrue(admin.check_password("admin@motoshop"))
        self.assertTrue(cashier.check_password("cashier"))
        self.assertEqual([group.name for group in admin.groups.all()], ["Admin"])
        self.assertEqual([group.name for group in cashier.groups.all()], ["Cashier"])

    def test_login_accepts_fixed_credentials(self):
        ensure_fixed_users()
        credentials = [
            ("admin", "admin@motoshop"),
            ("cashier", "cashier"),
        ]
        for username, password in credentials:
            with self.subTest(username=username):
                response = self.client.post(
                    reverse("login"),
                    {"username": username, "password": password},
                )
                self.assertEqual(response.status_code, 302)
                self.assertEqual(response["Location"], "/")
                self.client.logout()

    def test_wrong_password_shows_error(self):
        ensure_fixed_users()
        response = self.client.post(
            reverse("login"),
            {"username": "admin", "password": "wrong-password"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Wrong username or password")

    def test_logout_returns_to_login_page(self):
        login_as(self.client, "cashier")
        response = self.client.post(reverse("logout"))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("login"))
        self.assertEqual(self.client.get("/").status_code, 302)

    def test_clearing_sessions_on_startup_logs_existing_browsers_out(self):
        login_as(self.client, "cashier")
        self.assertEqual(self.client.get("/").status_code, 200)

        clear_all_sessions()

        response = self.client.get("/")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response["Location"].startswith(reverse("login") + "?next="))

    def test_server_startup_clears_sessions_before_serving(self):
        import serve

        login_as(self.client, "cashier")
        self.assertEqual(self.client.get("/").status_code, 200)
        with mock.patch("waitress.serve") as fake_serve:
            result = serve.main(["--host", "127.0.0.1", "--port", "8123"])
        self.assertEqual(result, 0)
        fake_serve.assert_called_once()
        self.assertEqual(self.client.get("/").status_code, 302)


class RoleAccessTests(TestCase):
    def test_anonymous_visitors_are_redirected_to_login(self):
        for url in ALL_PAGES:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertTrue(
                    response["Location"].startswith(reverse("login") + "?next=")
                )

    def test_health_check_stays_public(self):
        self.assertEqual(self.client.get("/health/").status_code, 200)

    def test_admin_can_open_all_pages_and_sees_all_links(self):
        login_as(self.client, "admin")
        for url in ALL_PAGES:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

        dashboard = self.client.get("/")
        for url in ["/inventory/", "/reports/", "/settings/", "/users/"]:
            self.assertContains(dashboard, f'href="{url}"')
        self.assertNotContains(dashboard, 'href="/sales/refunds/"')
        self.assertContains(dashboard, "Admin")

    def test_cashier_sees_only_cashier_links(self):
        login_as(self.client, "cashier")
        dashboard = self.client.get("/")
        self.assertEqual(dashboard.status_code, 200)

        for url in ["/cashier/", "/inventory/", "/sales/", "/sales/refunds/"]:
            self.assertContains(dashboard, f'href="{url}"')
        for url in ["/reports/", "/settings/", "/users/"]:
            self.assertNotContains(dashboard, f'href="{url}"')
        self.assertContains(dashboard, "Cashier")

    def test_cashier_can_use_dashboard_pos_inventory_and_sales(self):
        login_as(self.client, "cashier")
        for url in ["/", "/cashier/", "/inventory/", "/sales/", "/sales/refunds/"]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_cashier_cannot_open_admin_pages_or_actions(self):
        login_as(self.client, "cashier")
        for url in [
            "/reports/",
            "/reports/export/",
            "/reports/export/pdf/",
            "/settings/",
            "/users/",
        ]:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertEqual(response["Location"], reverse("dashboard:index"))

        blocked_posts = [
            "inventory:product_delete",
            "settings:save",
            "settings:backup",
            "reports:export",
            "reports:pdf",
            "users:create",
            "users:edit",
            "users:delete",
        ]
        for url_name in blocked_posts:
            with self.subTest(url_name=url_name):
                args = [1] if url_name in {
                    "inventory:product_delete",
                    "users:edit",
                    "users:delete",
                } else []
                response = self.client.post(reverse(url_name, args=args))
                self.assertEqual(response.status_code, 302)
                self.assertEqual(response["Location"], reverse("dashboard:index"))
