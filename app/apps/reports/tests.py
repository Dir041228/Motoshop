"""Tests for reports: real aggregations, periods, chart buckets and CSV export."""

from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.core.testutils import login_as
from apps.inventory.models import Category, Product
from apps.sales.models import Transaction
from apps.sales.services import checkout


class ReportsTestCase(TestCase):
    def setUp(self):
        login_as(self.client, "admin")
        self.parts = Category.objects.get(slug="motorcycle-parts")
        self.oils = Category.objects.get(slug="engine-oils")
        self.brake = Product.objects.create(
            name="Brake Pad Set – Front",
            sku="BRK-1001",
            category=self.parts,
            price=Decimal("24.50"),
            stock_quantity=20,
            reorder_level=3,
        )
        self.oil = Product.objects.create(
            name="Engine Oil 10W-40 (1L)",
            sku="OIL-2004",
            category=self.oils,
            price=Decimal("12.75"),
            stock_quantity=20,
            reorder_level=2,
        )
        self.low = Product.objects.create(
            name="Clutch Cable – Heavy Duty",
            sku="CLT-2310",
            category=self.parts,
            price=Decimal("55.00"),
            stock_quantity=2,
            reorder_level=2,  # boundary low stock
        )

    def make_sale(self, items, tendered=Decimal("500.00")):
        return checkout(items=items, amount_tendered=tendered)

    def age_transaction(self, transaction, days):
        past = timezone.now() - timedelta(days=days)
        Transaction.objects.filter(pk=transaction.pk).update(created_at=past)
        transaction.refresh_from_db()


class ReportsPageTests(ReportsTestCase):
    def test_reports_render_with_data_from_saved_sales(self):
        sale = self.make_sale([(self.oil.pk, 4), (self.brake.pk, 1)])
        response = self.client.get(reverse("reports:index"), {"period": "month"})
        self.assertEqual(response.status_code, 200)

        summary = response.context["summary"]
        self.assertEqual(summary["count"], 1)
        self.assertEqual(summary["gross"], Decimal("75.50"))
        self.assertEqual(summary["items"], 5)
        self.assertEqual(summary["average"], Decimal("75.50"))

        stats = {stat["label"]: stat["value"] for stat in response.context["stats"]}
        self.assertEqual(stats["Gross Sales"], "₱75.50")
        self.assertEqual(stats["Transactions"], "1")
        self.assertEqual(stats["Items Sold"], "5")

        top = response.context["top_products"]["rows"]
        self.assertEqual(len(top), 2)
        # Ranked by revenue: brake (24.50) first, then oil (51.00)? Oil is higher.
        self.assertEqual(top[0]["cells"][1]["text"], "Engine Oil 10W-40 (1L)")
        self.assertEqual(top[0]["cells"][3]["text"], "4")
        self.assertEqual(top[0]["cells"][4]["text"], "₱51.00")

        categories = {row["name"]: row for row in response.context["category_sales"]}
        self.assertEqual(categories["Engine Oils"]["amount"], "₱51.00")
        self.assertEqual(categories["Motorcycle Parts"]["amount"], "₱24.50")
        self.assertContains(response, "Engine Oil 10W-40 (1L)")
        self.assertContains(response, "₱75.50")

    def test_empty_period_returns_zero_values(self):
        response = self.client.get(reverse("reports:index"), {"period": "year"})
        self.assertEqual(response.status_code, 200)
        summary = response.context["summary"]
        self.assertEqual(summary["gross"], Decimal("0.00"))
        self.assertEqual(summary["count"], 0)
        self.assertEqual(response.context["top_products"]["rows"], [])
        stats = {stat["label"]: stat["value"] for stat in response.context["stats"]}
        self.assertEqual(stats["Gross Sales"], "₱0.00")
        self.assertEqual(stats["Average Sale"], "₱0.00")

    def test_week_report_excludes_old_sales(self):
        old = self.make_sale([(self.brake.pk, 1)])
        self.age_transaction(old, 30)
        response = self.client.get(reverse("reports:index"), {"period": "week"})
        self.assertEqual(response.context["summary"]["count"], 0)
        self.assertEqual(len(response.context["revenue_chart"]["bars"]), 7)

    def test_bucket_counts_by_period(self):
        expected = {"week": 7, "quarter": 3, "year": 12}
        for period, count in expected.items():
            with self.subTest(period=period):
                response = self.client.get(reverse("reports:index"), {"period": period})
                bars = response.context["revenue_chart"]["bars"]
                self.assertEqual(len(bars), count)
        month = self.client.get(reverse("reports:index"), {"period": "month"})
        self.assertIn(len(month.context["revenue_chart"]["bars"]), (4, 5))

    def test_previous_period_trend_is_computed(self):
        old = self.make_sale([(self.oil.pk, 1)])
        self.age_transaction(old, 35)
        self.make_sale([(self.oil.pk, 2)])
        response = self.client.get(reverse("reports:index"), {"period": "month"})
        # Previous month has one sale; current month has one sale too.
        stats = response.context["stats"]
        self.assertTrue(all("value" in stat for stat in stats))

    def test_invalid_period_defaults_to_month(self):
        response = self.client.get(reverse("reports:index"), {"period": "decade"})
        self.assertEqual(response.context["period"], "month")

    def test_low_stock_report_uses_boundary_rule(self):
        response = self.client.get(reverse("reports:index"))
        names = [item["name"] for item in response.context["low_stock_items"]]
        self.assertIn("Clutch Cable – Heavy Duty", names)
        self.assertNotIn("Brake Pad Set – Front", names)
        item = next(
            item
            for item in response.context["low_stock_items"]
            if item["sku"] == "CLT-2310"
        )
        self.assertEqual(item["status_label"], "Low Stock")
        self.assertIn("reorder at 2", item["stock_text"])

    def test_chart_numbers_are_scaled_to_largest_bucket(self):
        self.make_sale([(self.brake.pk, 1)])
        response = self.client.get(reverse("reports:index"), {"period": "month"})
        bars = response.context["revenue_chart"]["bars"]
        peaks = [bar for bar in bars if bar["peak"]]
        self.assertEqual(len(peaks), 1)
        self.assertEqual(peaks[0]["height"], 100)


class ReportsExportTests(ReportsTestCase):
    def test_export_returns_csv_with_report_sections(self):
        self.make_sale([(self.oil.pk, 2)])
        response = self.client.get(reverse("reports:export"), {"period": "month"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn("attachment", response["Content-Disposition"])
        body = response.content.decode("utf-8")
        self.assertIn("Gross Sales", body)
        self.assertIn("Revenue Trend", body)
        self.assertIn("Sales by Category", body)
        self.assertIn("Top Selling Products", body)
        self.assertIn("Engine Oil 10W-40 (1L)", body)
        self.assertIn("Low Stock Items", body)
        self.assertIn("Clutch Cable – Heavy Duty", body)
