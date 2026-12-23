"""Dashboard tests: real stats, chart, recent transactions and low-stock alerts."""

from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.cashier.views import index as _cashier_index  # noqa: F401
from apps.core.testutils import login_as
from apps.inventory.models import Category, Product
from apps.sales.services import checkout


class EmptyDashboardTests(TestCase):
    def setUp(self):
        login_as(self.client, "admin")

    def test_dashboard_with_no_data_shows_zeros(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        stats = {stat["label"]: stat["value"] for stat in response.context["stats"]}
        self.assertEqual(stats["Today's Sales"], "₱0.00")
        self.assertEqual(stats["Total Products"], "0")
        self.assertEqual(stats["Low Stock Items"], "0")
        self.assertEqual(stats["Total Transactions"], "0")
        chart = response.context["sales_chart"]
        self.assertEqual(len(chart["days"]), 7)
        self.assertTrue(all(day["height"] == 0 for day in chart["days"]))
        self.assertEqual(chart["total"], "₱0.00")
        self.assertEqual(chart["change"], "")
        self.assertEqual(response.context["recent_transactions"]["rows"], [])
        self.assertEqual(response.context["low_stock_items"], [])


class DashboardDataTests(TestCase):
    def setUp(self):
        login_as(self.client, "admin")
        parts = Category.objects.get(slug="motorcycle-parts")
        oils = Category.objects.get(slug="engine-oils")
        self.brake = Product.objects.create(
            name="Brake Pad Set – Front",
            sku="BRK-1001",
            category=parts,
            price=Decimal("24.50"),
            stock_quantity=10,
            reorder_level=3,
        )
        self.oil = Product.objects.create(
            name="Engine Oil 10W-40 (1L)",
            sku="OIL-2004",
            category=oils,
            price=Decimal("12.75"),
            stock_quantity=2,
            reorder_level=2,  # boundary low stock
        )
        self.empty = Product.objects.create(
            name="Oil Filter – Universal",
            sku="FLT-3002",
            category=parts,
            price=Decimal("8.50"),
            stock_quantity=0,
            reorder_level=2,  # out of stock
        )

    def test_dashboard_shows_real_totals_and_sale(self):
        sale = checkout(
            items=[(self.oil.pk, 2)],
            amount_tendered=Decimal("50.00"),
            customer_name="Marco Reyes",
        )
        response = self.client.get("/")
        stats = {stat["label"]: stat["value"] for stat in response.context["stats"]}
        self.assertEqual(stats["Today's Sales"], "₱25.50")
        self.assertEqual(stats["Total Products"], "3")
        self.assertEqual(stats["Low Stock Items"], "2")
        self.assertEqual(stats["Total Transactions"], "1")

        rows = response.context["recent_transactions"]["rows"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["cells"][0]["text"], sale.receipt_number)
        self.assertEqual(rows[0]["cells"][1]["text"], "Marco Reyes")
        self.assertEqual(rows[0]["cells"][3]["text"], "₱25.50")

        chart = response.context["sales_chart"]
        self.assertEqual(chart["total"], "₱25.50")
        last_day = chart["days"][-1]
        self.assertTrue(last_day["peak"])
        self.assertEqual(last_day["height"], 100)

        low_items = response.context["low_stock_items"]
        low_names = [item["name"] for item in low_items]
        self.assertEqual(
            set(low_names), {"Oil Filter – Universal", "Engine Oil 10W-40 (1L)"}
        )
        self.assertTrue(all(item["status_label"] == "Out of Stock" for item in low_items))

    def test_dashboard_reflects_inventory_adjustment_from_inventory_view(self):
        # Brake is in stock (10 > 3). Reduce it to the boundary via the stock view.
        self.client.post(
            reverse("inventory:stock_adjust", args=[self.brake.pk]),
            {"adjustment_type": "out", "quantity": "7", "reason": "Stock count correction"},
        )
        dashboard = self.client.get("/")
        low_names = [item["name"] for item in dashboard.context["low_stock_items"]]
        self.assertIn("Brake Pad Set – Front", low_names)

        inventory = self.client.get(reverse("inventory:index"))
        row = next(p for p in inventory.context["products"] if p["sku"] == "BRK-1001")
        self.assertEqual(row["status_label"], "Low Stock")

        # Restock above the minimum level and check it clears everywhere.
        self.client.post(
            reverse("inventory:stock_adjust", args=[self.brake.pk]),
            {"adjustment_type": "in", "quantity": "5", "reason": "Supplier delivery"},
        )
        dashboard = self.client.get("/")
        low_names = [item["name"] for item in dashboard.context["low_stock_items"]]
        self.assertNotIn("Brake Pad Set – Front", low_names)
        inventory = self.client.get(reverse("inventory:index"))
        row = next(p for p in inventory.context["products"] if p["sku"] == "BRK-1001")
        self.assertEqual(row["status_label"], "In Stock")

    def test_dashboard_updates_after_sale_lowers_stock(self):
        # Brake starts above its reorder level.
        self.assertEqual(self.brake.stock_status, "in_stock")
        checkout(items=[(self.brake.pk, 8)], amount_tendered=Decimal("500.00"))
        self.brake.refresh_from_db()
        self.assertEqual(self.brake.stock_quantity, 2)
        self.assertEqual(self.brake.stock_status, "low_stock")

        dashboard = self.client.get("/")
        low_names = [item["name"] for item in dashboard.context["low_stock_items"]]
        self.assertIn("Brake Pad Set – Front", low_names)
        inventory = self.client.get(reverse("inventory:index"))
        row = next(p for p in inventory.context["products"] if p["sku"] == "BRK-1001")
        self.assertEqual(row["status_label"], "Low Stock")

    def test_recent_transactions_fall_back_to_latest_when_none_today(self):
        from apps.sales.models import Transaction
        from django.utils import timezone
        from datetime import timedelta

        sale = checkout(items=[(self.brake.pk, 1)], amount_tendered=Decimal("100.00"))
        Transaction.objects.filter(pk=sale.pk).update(
            created_at=timezone.now() - timedelta(days=2)
        )
        response = self.client.get("/")
        rows = response.context["recent_transactions"]["rows"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["cells"][0]["text"], sale.receipt_number)
