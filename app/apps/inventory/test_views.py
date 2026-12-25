"""View tests for inventory: product CRUD, stock adjustments, search and filters."""

from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.core.testutils import login_as
from apps.shop_settings.models import ShopSettings

from .models import Category, Product, StockMovement


class InventoryViewTestCase(TestCase):
    def setUp(self):
        login_as(self.client, "admin")
        self.parts = Category.objects.get(slug="motorcycle-parts")
        self.oils = Category.objects.get(slug="engine-oils")
        self.brake = Product.objects.create(
            name="Brake Pad Set – Front",
            sku="BRK-1001",
            brand="Keeway",
            category=self.parts,
            price=Decimal("24.50"),
            stock_quantity=10,
        )
        self.oil = Product.objects.create(
            name="Engine Oil 10W-40 (1L)",
            sku="OIL-2004",
            category=self.oils,
            price=Decimal("12.75"),
            stock_quantity=2,  # below 10: low stock
        )
        self.filtered = Product.objects.create(
            name="Oil Filter – Universal",
            sku="FLT-3002",
            category=self.parts,
            price=Decimal("8.50"),
            stock_quantity=0,  # out of stock
        )

    def product_payload(self, **overrides):
        data = {
            "name": "Clutch Cable – Heavy Duty",
            "sku": "clt-2310",
            "brand": "Yamaha",
            "category": self.parts.pk,
            "price": "55.00",
            "stock_quantity": "8",
            "unit": "pcs",
            "description": "Heavy duty cable",
        }
        data.update(overrides)
        return data


class CashierInventoryAccessTests(InventoryViewTestCase):
    def setUp(self):
        super().setUp()
        login_as(self.client, "cashier")

    def test_cashier_can_open_inventory_and_add_product(self):
        response = self.client.get(reverse("inventory:index"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Add Product")
        self.assertNotContains(response, "Archive Product")

        response = self.client.post(
            reverse("inventory:product_create"), self.product_payload()
        )
        self.assertEqual(response.status_code, 302)
        product = Product.objects.get(sku="CLT-2310")
        self.assertEqual(product.stock_quantity, 8)
        movement = StockMovement.objects.get(product=product)
        self.assertEqual(movement.created_by.username, "cashier")

    def test_cashier_can_adjust_stock(self):
        response = self.client.post(
            reverse("inventory:stock_adjust", args=[self.oil.pk]),
            {"product": self.oil.pk, "adjustment_type": "in", "quantity": "5", "reason": "Delivery"},
        )
        self.assertEqual(response.status_code, 302)
        self.oil.refresh_from_db()
        self.assertEqual(self.oil.stock_quantity, 7)

    def test_cashier_cannot_archive_products(self):
        response = self.client.post(
            reverse("inventory:product_delete", args=[self.brake.pk])
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("dashboard:index"))
        self.brake.refresh_from_db()
        self.assertTrue(self.brake.is_active)


class ProductCrudTests(InventoryViewTestCase):
    def test_create_product_saves_and_logs_opening_stock(self):
        response = self.client.post(reverse("inventory:product_create"), self.product_payload())
        self.assertEqual(response.status_code, 302)
        product = Product.objects.get(sku="CLT-2310")
        self.assertEqual(product.name, "Clutch Cable – Heavy Duty")
        self.assertEqual(product.brand, "Yamaha")
        self.assertEqual(product.price, Decimal("55.00"))
        self.assertEqual(product.stock_quantity, 8)
        movement = StockMovement.objects.get(product=product)
        self.assertEqual(movement.adjustment_type, "in")
        self.assertEqual(movement.quantity, 8)
        self.assertEqual(movement.stock_before, 0)
        self.assertEqual(movement.stock_after, 8)
        self.assertEqual(movement.reason, "Opening stock")

    def test_create_product_without_sku_field_generates_one(self):
        data = self.product_payload()
        data.pop("sku")
        response = self.client.post(reverse("inventory:product_create"), data)
        self.assertEqual(response.status_code, 302)
        product = Product.objects.get(name="Clutch Cable – Heavy Duty")
        self.assertTrue(product.sku.startswith("SKU-"))
        page = self.client.get(reverse("inventory:index"))
        self.assertNotContains(page, 'name="sku"')

    def test_create_product_with_new_category(self):
        response = self.client.post(
            reverse("inventory:product_create"),
            self.product_payload(category="__new__", new_category="Helmet Locks"),
        )
        self.assertEqual(response.status_code, 302)
        category = Category.objects.get(name="Helmet Locks")
        self.assertEqual(category.slug, "helmet-locks")
        product = Product.objects.get(sku="CLT-2310")
        self.assertEqual(product.category, category)

    def test_create_product_with_new_unit(self):
        response = self.client.post(
            reverse("inventory:product_create"),
            self.product_payload(unit="__new__", new_unit="Boxes"),
        )
        self.assertEqual(response.status_code, 302)
        product = Product.objects.get(sku="CLT-2310")
        self.assertEqual(product.unit, "boxes")
        page = self.client.get(reverse("inventory:index"))
        self.assertContains(page, 'value="boxes"')

    def test_create_product_with_new_category_requires_a_name(self):
        response = self.client.post(
            reverse("inventory:product_create"),
            self.product_payload(category="__new__", new_category=""),
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("new_category", response.context["form"].errors)
        self.assertFalse(Product.objects.filter(sku="CLT-2310").exists())

    def test_create_product_with_zero_stock_has_no_movement(self):
        response = self.client.post(
            reverse("inventory:product_create"), self.product_payload(stock_quantity="0")
        )
        self.assertEqual(response.status_code, 302)
        product = Product.objects.get(sku="CLT-2310")
        self.assertEqual(product.stock_quantity, 0)
        self.assertFalse(StockMovement.objects.filter(product=product).exists())

    def test_create_rejects_zero_price_and_keeps_page_open(self):
        response = self.client.post(
            reverse("inventory:product_create"), self.product_payload(price="0")
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Product.objects.filter(sku="CLT-2310").exists())
        self.assertTrue(response.context["open_modal"] == "product-modal")
        self.assertTrue(response.context["form"].errors)

    def test_create_rejects_duplicate_sku_case_insensitive(self):
        response = self.client.post(
            reverse("inventory:product_create"), self.product_payload(sku="brk-1001")
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Product.objects.filter(sku="CLT-2310").exists())
        self.assertIn("sku", response.context["form"].errors)

    def test_create_rejects_negative_stock(self):
        response = self.client.post(
            reverse("inventory:product_create"), self.product_payload(stock_quantity="-5")
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Product.objects.filter(sku="CLT-2310").exists())

    def test_create_requires_category(self):
        response = self.client.post(
            reverse("inventory:product_create"), self.product_payload(category="")
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Product.objects.filter(sku="CLT-2310").exists())

    def test_edit_product_updates_fields_and_ignores_stock_changes(self):
        response = self.client.post(
            reverse("inventory:product_edit", args=[self.brake.pk]),
            self.product_payload(
                name="Brake Pad Set – Rear",
                sku="BRK-1002",
                stock_quantity="999",
                price="26.00",
            ),
        )
        self.assertEqual(response.status_code, 302)
        self.brake.refresh_from_db()
        self.assertEqual(self.brake.name, "Brake Pad Set – Rear")
        self.assertEqual(self.brake.sku, "BRK-1002")
        self.assertEqual(self.brake.price, Decimal("26.00"))
        self.assertEqual(self.brake.stock_quantity, 10)  # unchanged
        self.assertFalse(StockMovement.objects.filter(product=self.brake).exists())

    def test_edit_product_rejects_duplicate_sku(self):
        response = self.client.post(
            reverse("inventory:product_edit", args=[self.brake.pk]),
            self.product_payload(sku="oil-2004"),
        )
        self.assertEqual(response.status_code, 200)
        self.brake.refresh_from_db()
        self.assertEqual(self.brake.sku, "BRK-1001")

    def test_edit_requires_post(self):
        response = self.client.get(reverse("inventory:product_edit", args=[self.brake.pk]))
        self.assertEqual(response.status_code, 405)

    def test_archive_product_hides_it_from_listing_but_keeps_record(self):
        response = self.client.post(reverse("inventory:product_delete", args=[self.brake.pk]))
        self.assertEqual(response.status_code, 302)
        self.brake.refresh_from_db()
        self.assertFalse(self.brake.is_active)
        listing = self.client.get(reverse("inventory:index"))
        self.assertNotContains(listing, "BRK-1001")


class StockAdjustmentTests(InventoryViewTestCase):
    def test_stock_in_increases_stock_and_logs_movement(self):
        response = self.client.post(
            reverse("inventory:stock_adjust", args=[self.brake.pk]),
            {"adjustment_type": "in", "quantity": "5", "reason": "Supplier delivery"},
        )
        self.assertEqual(response.status_code, 302)
        self.brake.refresh_from_db()
        self.assertEqual(self.brake.stock_quantity, 15)
        movement = StockMovement.objects.get(product=self.brake)
        self.assertEqual(movement.adjustment_type, "in")
        self.assertEqual(movement.stock_before, 10)
        self.assertEqual(movement.stock_after, 15)
        self.assertEqual(movement.reason, "Supplier delivery")

    def test_stock_out_decreases_stock_and_logs_movement(self):
        response = self.client.post(
            reverse("inventory:stock_adjust", args=[self.brake.pk]),
            {"adjustment_type": "out", "quantity": "2", "reason": "Damaged item"},
        )
        self.assertEqual(response.status_code, 302)
        self.brake.refresh_from_db()
        self.assertEqual(self.brake.stock_quantity, 8)
        movement = StockMovement.objects.get(product=self.brake)
        self.assertEqual(movement.adjustment_type, "out")
        self.assertEqual(movement.stock_before, 10)
        self.assertEqual(movement.stock_after, 8)

    def test_stock_out_more_than_available_is_rejected(self):
        response = self.client.post(
            reverse("inventory:stock_adjust", args=[self.brake.pk]),
            {"adjustment_type": "out", "quantity": "11", "reason": "Correction"},
        )
        self.assertEqual(response.status_code, 200)
        self.brake.refresh_from_db()
        self.assertEqual(self.brake.stock_quantity, 10)
        self.assertFalse(StockMovement.objects.exists())

    def test_stock_out_requires_reason(self):
        response = self.client.post(
            reverse("inventory:stock_adjust", args=[self.brake.pk]),
            {"adjustment_type": "out", "quantity": "1", "reason": ""},
        )
        self.assertEqual(response.status_code, 200)
        self.brake.refresh_from_db()
        self.assertEqual(self.brake.stock_quantity, 10)
        self.assertFalse(StockMovement.objects.exists())

    def test_zero_quantity_is_rejected(self):
        response = self.client.post(
            reverse("inventory:stock_adjust", args=[self.brake.pk]),
            {"adjustment_type": "in", "quantity": "0", "reason": "Delivery"},
        )
        self.assertEqual(response.status_code, 200)
        self.brake.refresh_from_db()
        self.assertEqual(self.brake.stock_quantity, 10)
        self.assertFalse(StockMovement.objects.exists())

    def test_stock_below_ten_marks_low_stock_on_inventory_page(self):
        self.client.post(
            reverse("inventory:stock_adjust", args=[self.brake.pk]),
            {"adjustment_type": "out", "quantity": "7", "reason": "Stock count correction"},
        )
        self.brake.refresh_from_db()
        self.assertEqual(self.brake.stock_quantity, 3)
        self.assertEqual(self.brake.stock_status, "low_stock")
        page = self.client.get(reverse("inventory:index"))
        self.assertContains(page, "Low Stock")

    def test_product_modal_has_no_cost_or_minimum_stock_fields(self):
        page = self.client.get(reverse("inventory:index"))
        self.assertNotContains(page, "Cost price")
        self.assertNotContains(page, "Minimum stock level")
        self.assertNotContains(page, 'name="cost_price"')
        self.assertNotContains(page, 'name="reorder_level"')
        self.assertNotContains(page, "Reorder at")

    def test_stock_adjust_requires_post(self):
        response = self.client.get(reverse("inventory:stock_adjust", args=[self.brake.pk]))
        self.assertEqual(response.status_code, 405)


class InventoryListingTests(InventoryViewTestCase):
    def test_listing_shows_products_and_currency(self):
        response = self.client.get(reverse("inventory:index"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Brake Pad Set – Front")
        self.assertContains(response, "OIL-2004")
        self.assertContains(response, "₱24.50")
        self.assertContains(response, "₱270.50")  # stock value at selling price

    def test_search_by_name_and_sku(self):
        response = self.client.get(reverse("inventory:index"), {"q": "brake"})
        names = [p["name"] for p in response.context["products"]]
        self.assertEqual(names, ["Brake Pad Set – Front"])
        response = self.client.get(reverse("inventory:index"), {"q": "flt-3002"})
        names = [p["name"] for p in response.context["products"]]
        self.assertEqual(names, ["Oil Filter – Universal"])

    def test_filter_by_category(self):
        response = self.client.get(reverse("inventory:index"), {"category": "engine-oils"})
        names = [p["name"] for p in response.context["products"]]
        self.assertEqual(names, ["Engine Oil 10W-40 (1L)"])

    def test_filter_by_stock_status_boundary(self):
        response = self.client.get(reverse("inventory:index"), {"status": "low_stock"})
        self.assertEqual([p["sku"] for p in response.context["products"]], ["OIL-2004"])
        response = self.client.get(reverse("inventory:index"), {"status": "out_of_stock"})
        self.assertEqual([p["sku"] for p in response.context["products"]], ["FLT-3002"])
        response = self.client.get(reverse("inventory:index"), {"status": "in_stock"})
        self.assertEqual([p["sku"] for p in response.context["products"]], ["BRK-1001"])

    def test_stats_are_computed_from_database(self):
        response = self.client.get(reverse("inventory:index"))
        stats = {stat["label"]: stat["value"] for stat in response.context["stats"]}
        self.assertEqual(stats["Total Products"], "3")
        self.assertEqual(stats["Low Stock Items"], "2")  # below 10, including out of stock
        self.assertEqual(stats["Out of Stock"], "1")
        self.assertEqual(stats["Stock Value"], "₱270.50")

    def test_pagination_uses_page_size_setting(self):
        settings_row = ShopSettings.load()
        settings_row.page_size = 10
        settings_row.save()
        for index in range(10):
            Product.objects.create(
                name=f"Extra Product {index:02d}",
                sku=f"EXT-{index:03d}",
                category=self.parts,
                price=Decimal("10.00"),
                stock_quantity=5,
            )
        response = self.client.get(reverse("inventory:index"))
        self.assertEqual(len(response.context["products"]), 10)
        self.assertEqual(response.context["pagination"]["summary"], "Showing 1–10 of 13 products")
        self.assertEqual(response.context["pagination"]["next_url"], "?page=2")
        page_two = self.client.get(reverse("inventory:index"), {"page": 2})
        self.assertEqual(len(page_two.context["products"]), 3)
        self.assertEqual(page_two.context["pagination"]["previous_url"], "?page=1")

    def test_page_size_setting_controls_rows(self):
        settings_row = ShopSettings.load()
        settings_row.page_size = 10
        settings_row.save()
        for index in range(11):
            Product.objects.create(
                name=f"Product {index:02d}",
                sku=f"P-{index:03d}",
                category=self.parts,
                price=Decimal("10.00"),
                stock_quantity=5,
            )
        response = self.client.get(reverse("inventory:index"), {"q": "Product", "page": 2})
        self.assertEqual(len(response.context["products"]), 1)
        self.assertIn("q=Product", response.context["pagination"]["previous_url"])
