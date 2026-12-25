"""Shop settings and money formatting tests."""

import tempfile
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from django.test import TestCase, TransactionTestCase
from django.urls import reverse

from apps.core.formatting import format_money, quantize_money
from apps.core.testutils import login_as

from .models import ShopSettings


class ShopSettingsTests(TestCase):
    def test_default_currency_is_philippine_peso(self):
        settings_row = ShopSettings.load()
        self.assertEqual(settings_row.currency, "₱")
        self.assertEqual(settings_row.pk, 1)

    def test_settings_is_a_singleton(self):
        first = ShopSettings.load()
        first.name = "Updated Shop"
        first.save()
        second = ShopSettings.load()
        self.assertEqual(second.pk, 1)
        self.assertEqual(second.name, "Updated Shop")
        self.assertEqual(ShopSettings.objects.count(), 1)

    def test_saving_another_instance_reuses_primary_key(self):
        ShopSettings.load()
        extra = ShopSettings(name="Second")
        extra.save()
        self.assertEqual(ShopSettings.objects.count(), 1)
        self.assertEqual(ShopSettings.load().name, "Second")


class MoneyFormattingTests(TestCase):
    def test_money_rounds_half_up(self):
        self.assertEqual(quantize_money(Decimal("3.775")), Decimal("3.78"))
        self.assertEqual(quantize_money(Decimal("3.774")), Decimal("3.77"))

    def test_default_format_uses_peso(self):
        self.assertEqual(format_money(Decimal("1284.5")), "₱1,284.50")

    def test_custom_currency_argument(self):
        self.assertEqual(format_money(Decimal("12.75"), currency="$"), "$12.75")


class SettingsViewTests(TestCase):
    def setUp(self):
        login_as(self.client, "admin")

    def payload(self, **overrides):
        data = {
            "page_size": "10",
        }
        data.update(overrides)
        return data

    def test_index_shows_inventory_preferences_without_shop_info(self):
        response = self.client.get(reverse("settings:index"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Inventory Preferences")
        self.assertContains(response, "Never")  # no backup yet
        self.assertNotContains(response, "Shop Information")
        self.assertNotContains(response, 'name="shop_email"')

    def test_save_updates_settings_and_redirects(self):
        response = self.client.post(
            reverse("settings:save"),
            self.payload(page_size="25"),
        )
        self.assertEqual(response.status_code, 302)
        row = ShopSettings.load()
        self.assertEqual(row.page_size, 25)
        self.assertNotContains(
            self.client.get(reverse("settings:index")), "low-stock threshold"
        )
        page = self.client.get(reverse("settings:index"))
        self.assertContains(page, "Inventory Preferences")

    def test_save_leaves_hidden_shop_profile_unchanged(self):
        before = ShopSettings.load()
        original = (before.name, before.phone, before.email, before.address)
        response = self.client.post(
            reverse("settings:save"),
            self.payload(shop_name="Someone Else", shop_email="not-an-email", currency="$"),
        )
        self.assertEqual(response.status_code, 302)
        row = ShopSettings.load()
        self.assertEqual((row.name, row.phone, row.email, row.address), original)
        self.assertEqual(row.currency, "₱")

    def test_save_requires_post(self):
        self.assertEqual(self.client.get(reverse("settings:save")).status_code, 405)

    def test_backup_requires_post(self):
        self.assertEqual(self.client.get(reverse("settings:backup")).status_code, 405)


class BackupViewTests(TransactionTestCase):
    """Backup runs outside an open transaction, like a real request."""

    def setUp(self):
        login_as(self.client, "admin")

    def test_backup_creates_sqlite_copy_and_updates_timestamp(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch("apps.shop_settings.views.BACKUP_DIR", Path(tmp)):
                response = self.client.post(reverse("settings:backup"), follow=True)
            files = list(Path(tmp).glob("motoshop-*.sqlite3"))
            self.assertEqual(len(files), 1)
            self.assertGreater(files[0].stat().st_size, 0)
        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(ShopSettings.load().last_backup_at)
        self.assertContains(response, "Database backed up")
