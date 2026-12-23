"""View tests for sales history, receipts and CSV export."""

from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.core.testutils import login_as
from apps.inventory.models import Category, Product
from apps.shop_settings.models import ShopSettings

from .models import Transaction
from .services import checkout


class SalesHistoryTestCase(TestCase):
    def setUp(self):
        login_as(self.client, "cashier")
        parts = Category.objects.get(slug="motorcycle-parts")
        oils = Category.objects.get(slug="engine-oils")
        self.brake = Product.objects.create(
            name="Brake Pad Set – Front",
            sku="BRK-1001",
            category=parts,
            price=Decimal("24.50"),
            stock_quantity=20,
            reorder_level=3,
        )
        self.oil = Product.objects.create(
            name="Engine Oil 10W-40 (1L)",
            sku="OIL-2004",
            category=oils,
            price=Decimal("12.75"),
            stock_quantity=20,
            reorder_level=2,
        )

    def make_sale(self, product, quantity=1, tendered=Decimal("100.00"), customer="Marco Reyes"):
        return checkout(
            items=[(product.pk, quantity)],
            amount_tendered=tendered,
            customer_name=customer,
        )

    def age_transaction(self, transaction, days):
        past = timezone.now() - timedelta(days=days)
        Transaction.objects.filter(pk=transaction.pk).update(created_at=past)
        transaction.refresh_from_db()


class SalesListViewTests(SalesHistoryTestCase):
    def test_index_lists_transactions_with_currency_and_stats(self):
        sale = self.make_sale(self.oil, 1)
        response = self.client.get(reverse("sales:index"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, sale.receipt_number)
        self.assertContains(response, "Marco Reyes")
        self.assertContains(response, "₱12.75")
        stats = {stat["label"]: stat["value"] for stat in response.context["stats"]}
        self.assertEqual(stats["Today's Revenue"], "₱12.75")
        self.assertEqual(stats["Today's Transactions"], "1")
        self.assertEqual(stats["Average Sale"], "₱12.75")

    def test_search_by_receipt_and_customer(self):
        sale = self.make_sale(self.oil, 1, customer="Ana Dela Cruz")
        response = self.client.get(reverse("sales:index"), {"q": "Ana"})
        self.assertEqual(len(response.context["transactions"]), 1)
        response = self.client.get(reverse("sales:index"), {"q": sale.receipt_number})
        self.assertEqual(len(response.context["transactions"]), 1)
        response = self.client.get(reverse("sales:index"), {"q": "no-such-customer"})
        self.assertEqual(len(response.context["transactions"]), 0)

    def test_period_filters(self):
        recent = self.make_sale(self.oil, 1)
        old = self.make_sale(self.brake, 1)
        self.age_transaction(old, 10)

        today = self.client.get(reverse("sales:index"), {"period": "today"})
        self.assertEqual([tx["id"] for tx in today.context["transactions"]], [recent.pk])

        week = self.client.get(reverse("sales:index"), {"period": "7d"})
        self.assertEqual([tx["id"] for tx in week.context["transactions"]], [recent.pk])

        month = self.client.get(reverse("sales:index"), {"period": "30d"})
        self.assertEqual(len(month.context["transactions"]), 2)

        all_time = self.client.get(reverse("sales:index"), {"period": "all"})
        self.assertEqual(len(all_time.context["transactions"]), 2)

    def test_invalid_period_falls_back_to_today(self):
        old = self.make_sale(self.oil, 1)
        self.age_transaction(old, 10)
        response = self.client.get(reverse("sales:index"), {"period": "nonsense"})
        self.assertEqual(response.context["filters"]["period"], "today")
        self.assertEqual(len(response.context["transactions"]), 0)

    def test_status_filter(self):
        sale = self.make_sale(self.oil, 1)
        Transaction.objects.filter(pk=sale.pk).update(status=Transaction.Status.REFUNDED)
        response = self.client.get(reverse("sales:index"), {"status": "refunded"})
        self.assertEqual(len(response.context["transactions"]), 1)
        response = self.client.get(reverse("sales:index"), {"status": "paid"})
        self.assertEqual(len(response.context["transactions"]), 0)

    def test_pagination_page_size_setting(self):
        settings_row = ShopSettings.load()
        settings_row.page_size = 10
        settings_row.save()
        for _ in range(11):
            self.make_sale(self.oil, 1)
        response = self.client.get(reverse("sales:index"))
        self.assertEqual(len(response.context["transactions"]), 10)
        self.assertEqual(response.context["pagination"]["next_url"], "?page=2")
        page_two = self.client.get(reverse("sales:index"), {"page": 2})
        self.assertEqual(len(page_two.context["transactions"]), 1)


class ReceiptViewTests(SalesHistoryTestCase):
    def test_receipt_page_shows_saved_transaction(self):
        sale = self.make_sale(self.oil, 2, tendered=Decimal("50.00"))
        response = self.client.get(reverse("sales:receipt", args=[sale.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, sale.receipt_number)
        self.assertContains(response, "Engine Oil 10W-40 (1L)")
        self.assertContains(response, "₱12.75")
        self.assertContains(response, "₱25.50")
        self.assertNotContains(response, "Tax")
        self.assertContains(response, "Print Receipt")
        self.assertContains(response, "window.print()")

    def test_receipt_keeps_old_name_and_price_after_product_change(self):
        sale = self.make_sale(self.oil, 2)
        self.oil.name = "Engine Oil – New Formula"
        self.oil.price = Decimal("99.99")
        self.oil.save()

        response = self.client.get(reverse("sales:receipt", args=[sale.pk]))
        self.assertContains(response, "Engine Oil 10W-40 (1L)")
        self.assertContains(response, "₱12.75")
        self.assertNotContains(response, "New Formula")
        self.assertNotContains(response, "₱99.99")

    def test_missing_receipt_returns_404(self):
        self.assertEqual(self.client.get(reverse("sales:receipt", args=[9999])).status_code, 404)


class SalesExportTests(SalesHistoryTestCase):
    def test_export_returns_csv_rows_for_filtered_transactions(self):
        sale = self.make_sale(self.oil, 1, customer="Ana Dela Cruz")
        old = self.make_sale(self.brake, 1, customer="Jose Santos")
        self.age_transaction(old, 10)

        response = self.client.get(reverse("sales:export"), {"period": "today"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn("attachment", response["Content-Disposition"])
        body = response.content.decode("utf-8")
        self.assertIn(sale.receipt_number, body)
        self.assertIn("Ana Dela Cruz", body)
        self.assertIn("Paid", body)
        self.assertNotIn(old.receipt_number, body)

    def test_export_respects_q_filter(self):
        first = self.make_sale(self.oil, 1, customer="Ana Dela Cruz")
        second = self.make_sale(self.brake, 1, customer="Jose Santos")
        response = self.client.get(reverse("sales:export"), {"q": "Jose"})
        body = response.content.decode("utf-8")
        self.assertIn(second.receipt_number, body)
        self.assertNotIn(first.receipt_number, body)


class SalesPDFTests(SalesHistoryTestCase):
    def download(self, params=None):
        response = self.client.get(reverse("sales:pdf"), params or {})
        if response.streaming:
            body = b"".join(response.streaming_content)
        else:
            body = response.content
        return response, body

    def test_pdf_download_returns_valid_pdf_attachment(self):
        self.make_sale(self.oil, 1, customer="Ana Dela Cruz")
        response, body = self.download()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        today = timezone.localdate().isoformat()
        self.assertIn(
            f'attachment; filename="MotoShop-Sales-History-{today}.pdf"',
            response["Content-Disposition"],
        )
        self.assertTrue(body.startswith(b"%PDF-"))
        self.assertIn(b"%%EOF", body[-32:])
        self.assertEqual(response["Cache-Control"], "no-store")

    def test_empty_result_still_returns_pdf(self):
        response, body = self.download({"q": "no-such-customer"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(body.startswith(b"%PDF-"))

    def test_filter_query_is_accepted(self):
        self.make_sale(self.oil, 1, customer="Ana Dela Cruz")
        response, body = self.download(
            {"q": "Ana", "period": "7d", "status": "paid"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(body.startswith(b"%PDF-"))

    def test_pdf_download_requires_login(self):
        self.client.logout()
        response = self.client.get(reverse("sales:pdf"))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response["Location"].startswith(reverse("login") + "?next="))
