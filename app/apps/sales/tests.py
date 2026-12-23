"""Sales tests: checkout integrity, stock deduction and history snapshots."""

from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.core.roles import ensure_fixed_users
from apps.inventory.models import Category, Product, StockMovement

from .models import Transaction, TransactionItem
from .services import (
    CheckoutError,
    EmptyCartError,
    InsufficientStockError,
    InvalidPaymentError,
    InvalidQuantityError,
    ProductUnavailableError,
    checkout,
)


class CheckoutTestCase(TestCase):
    def setUp(self):
        parts = Category.objects.get(slug="motorcycle-parts")
        oils = Category.objects.get(slug="engine-oils")

        self.brake = Product.objects.create(
            name="Brake Pad Set – Front",
            sku="BRK-1001",
            category=parts,
            price=Decimal("24.50"),
            cost_price=Decimal("15.00"),
            stock_quantity=10,
            reorder_level=3,
        )
        self.oil = Product.objects.create(
            name="Engine Oil 10W-40 (1L)",
            sku="OIL-2004",
            category=oils,
            price=Decimal("12.75"),
            cost_price=Decimal("8.00"),
            stock_quantity=5,
            reorder_level=2,
        )
        self.out_of_stock = Product.objects.create(
            name="Oil Filter – Universal",
            sku="FLT-3002",
            category=parts,
            price=Decimal("8.50"),
            stock_quantity=0,
            reorder_level=2,
        )
        ensure_fixed_users()
        self.user = get_user_model().objects.get(username="cashier")


class CheckoutSuccessTests(CheckoutTestCase):
    def test_successful_checkout_saves_sale_items_deducts_stock_and_change(self):
        sale = checkout(
            items=[(self.oil.pk, 4), (self.brake.pk, 1)],
            amount_tendered=Decimal("100.00"),
            cashier=self.user,
            customer_name="Marco Reyes",
        )

        self.assertEqual(sale.receipt_number[:3], "TX-")
        self.assertEqual(sale.status, Transaction.Status.PAID)
        self.assertEqual(sale.payment_method, Transaction.PaymentMethod.CASH)
        self.assertEqual(sale.cashier, self.user)
        self.assertEqual(sale.customer_name, "Marco Reyes")

        # Totals are calculated on the server from database prices.
        self.assertEqual(sale.subtotal, Decimal("75.50"))
        self.assertEqual(sale.discount, Decimal("0.00"))
        self.assertEqual(sale.tax_rate, Decimal("0.0000"))
        self.assertEqual(sale.tax, Decimal("0.00"))
        self.assertEqual(sale.total, Decimal("75.50"))
        self.assertEqual(sale.amount_tendered, Decimal("100.00"))
        self.assertEqual(sale.change, Decimal("24.50"))

        items = {item.product_id: item for item in sale.items.all()}
        self.assertEqual(len(items), 2)
        oil_item = items[self.oil.pk]
        self.assertEqual(oil_item.quantity, 4)
        self.assertEqual(oil_item.unit_price, Decimal("12.75"))
        self.assertEqual(oil_item.line_total, Decimal("51.00"))
        self.assertEqual(items[self.brake.pk].line_total, Decimal("24.50"))

        self.oil.refresh_from_db()
        self.brake.refresh_from_db()
        self.assertEqual(self.oil.stock_quantity, 1)
        self.assertEqual(self.brake.stock_quantity, 9)
        self.assertEqual(self.oil.stock_status, "low_stock")  # 1 <= 2

        movements = StockMovement.objects.filter(adjustment_type="out")
        self.assertEqual(movements.count(), 2)
        oil_movement = movements.get(product=self.oil)
        self.assertEqual(oil_movement.quantity, 4)
        self.assertEqual(oil_movement.stock_before, 5)
        self.assertEqual(oil_movement.stock_after, 1)
        self.assertIn(sale.receipt_number, oil_movement.reason)

    def test_discount_without_tax(self):
        sale = checkout(
            items=[(self.oil.pk, 4), (self.brake.pk, 1)],
            amount_tendered=Decimal("80.00"),
            discount=Decimal("5.00"),
        )
        self.assertEqual(sale.subtotal, Decimal("75.50"))
        self.assertEqual(sale.discount, Decimal("5.00"))
        self.assertEqual(sale.tax, Decimal("0.00"))
        self.assertEqual(sale.total, Decimal("70.50"))
        self.assertEqual(sale.change, Decimal("9.50"))

    def test_duplicate_cart_lines_are_combined(self):
        sale = checkout(
            items=[(self.oil.pk, 2), (self.oil.pk, 2)],
            amount_tendered=Decimal("60.00"),
        )
        items = list(sale.items.all())
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].quantity, 4)
        self.oil.refresh_from_db()
        self.assertEqual(self.oil.stock_quantity, 1)

    def test_card_payment_uses_total_when_no_amount_is_given(self):
        sale = checkout(
            items=[(self.brake.pk, 1)],
            payment_method=Transaction.PaymentMethod.CARD,
        )
        self.assertEqual(sale.amount_tendered, sale.total)
        self.assertEqual(sale.change, Decimal("0.00"))
        self.assertEqual(sale.payment_method, Transaction.PaymentMethod.CARD)

    def test_receipt_numbers_increment(self):
        first = checkout(items=[(self.brake.pk, 1)], amount_tendered=Decimal("30.00"))
        second = checkout(items=[(self.brake.pk, 1)], amount_tendered=Decimal("30.00"))
        self.assertEqual(int(first.receipt_number[-4:]), 1)
        self.assertEqual(int(second.receipt_number[-4:]), 2)
        self.assertNotEqual(first.receipt_number, second.receipt_number)


class CheckoutRejectionTests(CheckoutTestCase):
    def assert_no_changes(self):
        self.assertEqual(Transaction.objects.count(), 0)
        self.assertEqual(TransactionItem.objects.count(), 0)
        self.assertEqual(StockMovement.objects.count(), 0)
        self.oil.refresh_from_db()
        self.brake.refresh_from_db()
        self.assertEqual(self.oil.stock_quantity, 5)
        self.assertEqual(self.brake.stock_quantity, 10)

    def test_insufficient_stock_rejects_sale_and_changes_nothing(self):
        with self.assertRaises(InsufficientStockError):
            checkout(items=[(self.oil.pk, 6)], amount_tendered=Decimal("500.00"))
        self.assert_no_changes()

    def test_one_bad_line_rolls_back_other_lines(self):
        with self.assertRaises(InsufficientStockError):
            checkout(
                items=[(self.brake.pk, 9), (self.oil.pk, 6)],
                amount_tendered=Decimal("500.00"),
            )
        self.assert_no_changes()

    def test_out_of_stock_product_is_rejected(self):
        with self.assertRaises(InsufficientStockError):
            checkout(
                items=[(self.out_of_stock.pk, 1)], amount_tendered=Decimal("50.00")
            )
        self.assert_no_changes()

    def test_insufficient_payment_is_rejected(self):
        with self.assertRaises(InvalidPaymentError):
            checkout(
                items=[(self.oil.pk, 4), (self.brake.pk, 1)],
                amount_tendered=Decimal("50.00"),
            )
        self.assert_no_changes()

    def test_cash_payment_without_amount_is_rejected(self):
        with self.assertRaises(InvalidPaymentError):
            checkout(items=[(self.brake.pk, 1)], amount_tendered=None)
        self.assert_no_changes()

    def test_empty_cart_is_rejected(self):
        with self.assertRaises(EmptyCartError):
            checkout(items=[], amount_tendered=Decimal("10.00"))
        self.assert_no_changes()

    def test_quantity_must_be_positive_integer(self):
        for bad in (0, -1, 1.5, "2"):
            with self.subTest(quantity=bad):
                with self.assertRaises(InvalidQuantityError):
                    checkout(
                        items=[(self.brake.pk, bad)], amount_tendered=Decimal("100.00")
                    )
        self.assert_no_changes()

    def test_unknown_product_is_rejected(self):
        with self.assertRaises(ProductUnavailableError):
            checkout(items=[(999999, 1)], amount_tendered=Decimal("100.00"))
        self.assert_no_changes()

    def test_inactive_product_is_rejected(self):
        self.brake.is_active = False
        self.brake.save(update_fields=["is_active"])
        with self.assertRaises(ProductUnavailableError):
            checkout(items=[(self.brake.pk, 1)], amount_tendered=Decimal("100.00"))
        self.oil.refresh_from_db()
        self.assertEqual(self.oil.stock_quantity, 5)
        self.assertEqual(Transaction.objects.count(), 0)

    def test_discount_more_than_subtotal_is_rejected(self):
        with self.assertRaises(CheckoutError):
            checkout(
                items=[(self.brake.pk, 1)],
                amount_tendered=Decimal("100.00"),
                discount=Decimal("100.00"),
            )
        self.assert_no_changes()

    def test_invalid_payment_method_is_rejected(self):
        with self.assertRaises(InvalidPaymentError):
            checkout(
                items=[(self.brake.pk, 1)],
                amount_tendered=Decimal("100.00"),
                payment_method="crypto",
            )
        self.assert_no_changes()

    def test_database_failure_rolls_back_sale_items_and_stock(self):
        calls = []

        def fail_on_second_movement(**kwargs):
            calls.append(kwargs)
            if len(calls) == 2:
                raise RuntimeError("Simulated database failure")
            return StockMovement(**kwargs)

        with patch.object(StockMovement.objects, "create", side_effect=fail_on_second_movement):
            with self.assertRaises(RuntimeError):
                checkout(
                    items=[(self.brake.pk, 1), (self.oil.pk, 1)],
                    amount_tendered=Decimal("100.00"),
                )

        self.assertEqual(len(calls), 2)  # second call failed after first deduction
        self.assert_no_changes()


class HistoricalIntegrityTests(CheckoutTestCase):
    def test_product_rename_and_reprice_do_not_change_past_sale(self):
        sale = checkout(
            items=[(self.oil.pk, 2)],
            amount_tendered=Decimal("50.00"),
        )
        item = sale.items.get()
        original_receipt = sale.receipt_number

        self.oil.name = "Engine Oil 10W-40 (New Name)"
        self.oil.sku = "OIL-NEW"
        self.oil.price = Decimal("99.99")
        self.oil.save()

        item.refresh_from_db()
        self.assertEqual(item.product_name, "Engine Oil 10W-40 (1L)")
        self.assertEqual(item.sku, "OIL-2004")
        self.assertEqual(item.unit_price, Decimal("12.75"))
        self.assertEqual(item.line_total, Decimal("25.50"))

        sale.refresh_from_db()
        self.assertEqual(sale.receipt_number, original_receipt)
        self.assertEqual(sale.subtotal, Decimal("25.50"))

    def test_transaction_total_must_be_covered_by_amount_tendered(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Transaction.objects.create(
                    receipt_number="TX-BAD-0001",
                    subtotal=Decimal("10.00"),
                    total=Decimal("10.00"),
                    amount_tendered=Decimal("5.00"),
                )

    def test_negative_line_total_is_rejected_by_database(self):
        sale = checkout(items=[(self.brake.pk, 1)], amount_tendered=Decimal("30.00"))
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                TransactionItem.objects.create(
                    transaction=sale,
                    product=self.brake,
                    product_name=self.brake.name,
                    sku=self.brake.sku,
                    unit_price=Decimal("24.50"),
                    quantity=1,
                    line_total=Decimal("-1.00"),
                )
