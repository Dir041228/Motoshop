"""Tests for admin-managed cashier accounts."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.core.roles import ROLE_CASHIER_GROUP, ensure_fixed_users
from apps.core.testutils import login_as

User = get_user_model()


class UserManagementTests(TestCase):
    def setUp(self):
        login_as(self.client, "admin")

    def create_payload(self, **overrides):
        data = {
            "name": "Juan Dela Cruz",
            "username": "juan",
            "password": "secret123",
        }
        data.update(overrides)
        return data

    def test_admin_sidebar_has_user_management_link(self):
        response = self.client.get(reverse("dashboard:index"))
        self.assertContains(response, 'href="/users/"')
        self.assertContains(response, "User Management")

    def test_index_lists_cashier_accounts(self):
        ensure_fixed_users()
        response = self.client.get(reverse("users:index"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Cashier Accounts")
        self.assertContains(response, "cashier")

    def test_admin_can_add_cashier_who_can_then_sign_in(self):
        response = self.client.post(reverse("users:create"), self.create_payload())
        self.assertEqual(response.status_code, 302)

        user = User.objects.get(username="juan")
        self.assertEqual(user.first_name, "Juan Dela Cruz")
        self.assertTrue(user.check_password("secret123"))
        self.assertEqual(
            [group.name for group in user.groups.all()], [ROLE_CASHIER_GROUP]
        )

        self.client.logout()
        login = self.client.post(
            reverse("login"), {"username": "juan", "password": "secret123"}
        )
        self.assertEqual(login.status_code, 302)
        self.assertEqual(login["Location"], "/")

    def test_create_requires_name_username_and_password(self):
        cases = [
            {"name": "", "username": "nopass", "password": "secret123"},
            {"name": "No Username", "username": "", "password": "secret123"},
            {"name": "No Password", "username": "nopass", "password": ""},
        ]
        for payload in cases:
            with self.subTest(payload=payload):
                response = self.client.post(reverse("users:create"), payload)
                self.assertEqual(response.status_code, 200)
                self.assertFalse(
                    User.objects.filter(username=payload["username"]).exists()
                )

    def test_duplicate_username_is_rejected_case_insensitively(self):
        self.client.post(reverse("users:create"), self.create_payload())
        response = self.client.post(
            reverse("users:create"),
            self.create_payload(name="Another Cashier", username="JUAN"),
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "already taken")
        self.assertEqual(User.objects.filter(username__iexact="juan").count(), 1)

    def test_admin_can_edit_cashier_credentials(self):
        self.client.post(reverse("users:create"), self.create_payload())
        user = User.objects.get(username="juan")

        response = self.client.post(
            reverse("users:edit", args=[user.pk]),
            {
                "name": "Juan D.",
                "username": "juan2",
                "password": "newpass",
            },
        )
        self.assertEqual(response.status_code, 302)

        user.refresh_from_db()
        self.assertEqual(user.first_name, "Juan D.")
        self.assertEqual(user.username, "juan2")
        self.assertTrue(user.check_password("newpass"))

    def test_editing_with_blank_password_keeps_current_password(self):
        self.client.post(reverse("users:create"), self.create_payload())
        user = User.objects.get(username="juan")

        response = self.client.post(
            reverse("users:edit", args=[user.pk]),
            {
                "name": "Juan Dela Cruz",
                "username": "juan",
                "password": "",
            },
        )
        self.assertEqual(response.status_code, 302)
        user.refresh_from_db()
        self.assertTrue(user.check_password("secret123"))

    def test_admin_accounts_cannot_be_edited_or_removed(self):
        admin = User.objects.get(username="admin")
        edit_response = self.client.post(
            reverse("users:edit", args=[admin.pk]),
            self.create_payload(username="admin2"),
        )
        delete_response = self.client.post(reverse("users:delete", args=[admin.pk]))
        self.assertEqual(edit_response.status_code, 404)
        self.assertEqual(delete_response.status_code, 404)
        self.assertTrue(User.objects.filter(pk=admin.pk).exists())

    def test_admin_can_remove_cashier(self):
        self.client.post(reverse("users:create"), self.create_payload())
        user = User.objects.get(username="juan")

        response = self.client.post(reverse("users:delete", args=[user.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(User.objects.filter(pk=user.pk).exists())

    def test_removed_default_cashier_stays_removed_after_migrate_hook(self):
        ensure_fixed_users()
        cashier = User.objects.get(username="cashier")

        self.client.post(reverse("users:delete", args=[cashier.pk]))
        ensure_fixed_users()
        self.assertFalse(User.objects.filter(username="cashier").exists())

    def test_edited_default_cashier_is_not_reset_by_migrate_hook(self):
        ensure_fixed_users()
        cashier = User.objects.get(username="cashier")
        self.client.post(
            reverse("users:edit", args=[cashier.pk]),
            {"name": "Ana", "username": "ana", "password": "newpass"},
        )
        ensure_fixed_users()
        cashier.refresh_from_db()
        self.assertEqual(cashier.username, "ana")
        self.assertEqual(cashier.first_name, "Ana")
        self.assertTrue(cashier.check_password("newpass"))

    def test_cashier_cannot_access_user_management(self):
        ensure_fixed_users()
        self.client.logout()
        login_as(self.client, "cashier")

        response = self.client.get(reverse("users:index"))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("dashboard:index"))

        response = self.client.post(
            reverse("users:create"), self.create_payload(username="blocked")
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("dashboard:index"))
        self.assertFalse(User.objects.filter(username="blocked").exists())
