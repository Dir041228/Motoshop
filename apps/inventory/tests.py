"""Model and business-rule tests for inventory: categories, products, stock."""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from .models import Category, Product, StockMovement


class CategorySeedTests(TestCase):
    def test_required_categories_exist(self):
        slugs = set(Category.objects.values_list("slug", flat=True))
        self.assertEqual(slugs, {"motorcycle-parts", "accessories", "engine-oils"})
        names = set(Category.objects.values_list("name", flat=True))
        self.assertEqual(names, {"Motorcycle Parts", "Accessories", "Engine Oils"})


class ProductModelTests(TestCase):
    def setUp(self):
        self.category = Category.objects.get(slug="motorcycle-parts")

    def make_product(self, **overrides):
        data = {
            "name": "Brake Pad Set – Front",
            "sku": "brk-1001",
            "brand": "Keeway",
            "category": self.category,
            "cost_price": Decimal("15.00"),
            "price": Decimal("24.50"),
            "stock_quantity": 8,
            "reorder_level": 3,
            "unit": Product.Unit.PCS,
        }
        data.update(overrides)
        return Product.objects.create(**data)

    def test_sku_is_saved_uppercase(self):
        product = self.make_product(sku=" brk-1001 ")
        self.assertEqual(product.sku, "BRK-1001")

    def test_duplicate_sku_is_rejected_by_database(self):
        self.make_product(sku="BRK-1001")
        with self.assertRaises(IntegrityError):
            self.make_product(sku="brk-1001")

    def test_selling_price_must_be_positive(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.make_product(sku="BAD-001", price=Decimal("0.00"))

    def test_negative_cost_price_is_rejected(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.make_product(sku="BAD-002", cost_price=Decimal("-1.00"))

    def test_negative_stock_is_rejected_by_database(self):
        product = self.make_product(sku="NEG-001")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Product.objects.filter(pk=product.pk).update(stock_quantity=-1)

    def test_full_clean_rejects_zero_price(self):
        product = Product(
            name="Free Item",
            sku="FREE-001",
            category=self.category,
            price=Decimal("0.00"),
        )
        with self.assertRaises(ValidationError):
            product.full_clean()

    def test_reorder_level_cannot_be_negative(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.make_product(sku="BAD-003", reorder_level=-1)

    def test_low_stock_boundary_stock_equals_reorder_level(self):
        product = self.make_product(sku="LOW-001", stock_quantity=3, reorder_level=3)
        self.assertTrue(product.is_low_stock)
        self.assertEqual(product.stock_status, "low_stock")
        self.assertEqual(product.stock_status_label, "Low Stock")

    def test_stock_below_reorder_level_is_low_stock(self):
        product = self.make_product(sku="LOW-002", stock_quantity=2, reorder_level=3)
        self.assertTrue(product.is_low_stock)
        self.assertEqual(product.stock_status, "low_stock")

    def test_stock_above_reorder_level_is_in_stock(self):
        product = self.make_product(sku="OK-001", stock_quantity=4, reorder_level=3)
        self.assertFalse(product.is_low_stock)
        self.assertEqual(product.stock_status, "in_stock")
        self.assertEqual(product.stock_status_label, "In Stock")

    def test_zero_stock_is_out_of_stock_and_low(self):
        product = self.make_product(sku="OUT-001", stock_quantity=0, reorder_level=0)
        self.assertTrue(product.is_out_of_stock)
        self.assertTrue(product.is_low_stock)
        self.assertEqual(product.stock_status, "out_of_stock")
        self.assertEqual(product.stock_status_label, "Out of Stock")

    def test_low_stock_queryset_matches_property(self):
        low = self.make_product(sku="LOW-003", stock_quantity=3, reorder_level=3)
        out = self.make_product(sku="OUT-002", stock_quantity=0, reorder_level=2)
        ok = self.make_product(sku="OK-002", stock_quantity=10, reorder_level=2)
        found = set(Product.objects.low_stock().values_list("pk", flat=True))
        self.assertEqual(found, {low.pk, out.pk})
        self.assertNotIn(ok.pk, found)


class StockMovementTests(TestCase):
    def setUp(self):
        self.category = Category.objects.get(slug="accessories")
        self.product = Product.objects.create(
            name="Riding Gloves",
            sku="ACC-1120",
            category=self.category,
            price=Decimal("21.00"),
            stock_quantity=10,
            reorder_level=2,
        )

    def test_movement_is_saved(self):
        movement = StockMovement.objects.create(
            product=self.product,
            adjustment_type=StockMovement.AdjustmentType.IN,
            quantity=5,
            stock_before=10,
            stock_after=15,
            reason="Supplier delivery",
        )
        self.assertEqual(movement.stock_after, 15)
        self.assertEqual(self.product.stock_movements.count(), 1)

    def test_quantity_must_be_positive(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                StockMovement.objects.create(
                    product=self.product,
                    adjustment_type=StockMovement.AdjustmentType.IN,
                    quantity=0,
                    stock_before=10,
                    stock_after=10,
                )

    def test_stock_after_cannot_be_negative(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                StockMovement.objects.create(
                    product=self.product,
                    adjustment_type=StockMovement.AdjustmentType.OUT,
                    quantity=20,
                    stock_before=10,
                    stock_after=-10,
                )
