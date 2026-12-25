"""Tests for refunds: service rules, cashier flow and owner records."""

from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.core.testutils import login_as
from apps.inventory.models import Category, Product, StockMovement

from .models import Transaction
from .services import RefundError, checkout, refund_transaction


class RefundTestCase(TestCase):
    def setUp(self):
        parts = Category.objects.get(slug="motorcycle-parts")
        self.product = Product.objects.create(
            name="Brake Pad Set – Front",
            sku="BRK-1001",
            category=parts,
            price=Decimal("24.50"),
            stock_quantity=20,
        )

    def make_sale(self, quantity=2, customer="Marco Reyes"):
        return checkout(
            items=[(self.product.pk, quantity)],
            amount_tendered=Decimal("100.00"),
            customer_name=customer,
        )


class RefundServiceTests(RefundTestCase):
    def test_refund_records_reason_and_returns_items_to_stock(self):
        sale = self.make_sale(quantity=2)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 18)

        cashier = login_as(self.client, "cashier")
        refunded = refund_transaction(
            transaction_id=sale.pk,
            reason="  Defective pad, customer returned it  ",
            user=cashier,
        )

        self.assertEqual(refunded.status, Transaction.Status.REFUNDED)
        self.assertEqual(refunded.refund_reason, "Defective pad, customer returned it")
        self.assertIsNotNone(refunded.refunded_at)
        self.assertEqual(refunded.refunded_by, cashier)

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 20)
        movement = StockMovement.objects.filter(
            product=self.product,
            adjustment_type=StockMovement.AdjustmentType.IN,
        ).get()
        self.assertEqual(movement.quantity, 2)
        self.assertIn(sale.receipt_number, movement.reason)
        self.assertEqual(movement.created_by, cashier)

    def test_reason_is_required(self):
        sale = self.make_sale()
        with self.assertRaisesMessage(RefundError, "Enter a reason"):
            refund_transaction(transaction_id=sale.pk, reason="   ")
        sale.refresh_from_db()
        self.assertEqual(sale.status, Transaction.Status.PAID)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 18)

    def test_reason_length_is_limited(self):
        sale = self.make_sale()
        with self.assertRaisesMessage(RefundError, "500 characters or fewer"):
            refund_transaction(transaction_id=sale.pk, reason="x" * 501)

    def test_cannot_refund_twice(self):
        sale = self.make_sale()
        refund_transaction(transaction_id=sale.pk, reason="Wrong part")
        with self.assertRaisesMessage(RefundError, "already been refunded"):
            refund_transaction(transaction_id=sale.pk, reason="Second try")
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 20)

    def test_only_paid_transactions_can_be_refunded(self):
        sale = self.make_sale()
        Transaction.objects.filter(pk=sale.pk).update(status=Transaction.Status.PENDING)
        with self.assertRaisesMessage(RefundError, "Only paid transactions"):
            refund_transaction(transaction_id=sale.pk, reason="Not paid yet")

    def test_missing_transaction_raises_refund_error(self):
        with self.assertRaisesMessage(RefundError, "no longer exists"):
            refund_transaction(transaction_id=9999, reason="No sale")


class RefundViewTests(RefundTestCase):
    def setUp(self):
        super().setUp()
        login_as(self.client, "cashier")

    def test_refunds_page_lists_sales_and_refund_reason(self):
        paid = self.make_sale(customer="Ana Dela Cruz")
        refunded = self.make_sale(customer="Jose Santos")
        refund_transaction(
            transaction_id=refunded.pk,
            reason="Wrong part fitted",
            user=login_as(self.client, "cashier"),
        )

        response = self.client.get(reverse("sales:refunds"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "sales/refunds.html")
        self.assertContains(response, paid.receipt_number)
        self.assertContains(response, refunded.receipt_number)
        self.assertContains(response, "Wrong part fitted")
        self.assertContains(response, f'data-modal-open="refund-modal-{paid.pk}"')
        self.assertNotContains(response, f'data-modal-open="refund-modal-{refunded.pk}"')

    def test_refunds_page_filters_by_status_and_search(self):
        paid = self.make_sale(customer="Ana Dela Cruz")
        refunded = self.make_sale(customer="Jose Santos")
        refund_transaction(transaction_id=refunded.pk, reason="Changed mind")

        paid_only = self.client.get(reverse("sales:refunds"), {"status": "paid"})
        self.assertEqual(
            [row["id"] for row in paid_only.context["transactions"]], [paid.pk]
        )

        found = self.client.get(reverse("sales:refunds"), {"q": "Jose"})
        self.assertEqual(
            [row["id"] for row in found.context["transactions"]], [refunded.pk]
        )

    def test_cashier_can_post_refund_with_reason(self):
        sale = self.make_sale()
        response = self.client.post(
            reverse("sales:refund", args=[sale.pk]),
            {"reason": "Customer changed mind"},
        )
        self.assertRedirects(response, reverse("sales:refunds"))
        sale.refresh_from_db()
        self.assertEqual(sale.status, Transaction.Status.REFUNDED)
        self.assertEqual(sale.refund_reason, "Customer changed mind")
        self.assertEqual(sale.refunded_by.username, "cashier")
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 20)

    def test_blank_reason_shows_error_and_keeps_sale_paid(self):
        sale = self.make_sale()
        response = self.client.post(
            reverse("sales:refund", args=[sale.pk]),
            {"reason": "   "},
            follow=True,
        )
        self.assertContains(response, "Enter a reason for the refund.")
        sale.refresh_from_db()
        self.assertEqual(sale.status, Transaction.Status.PAID)

    def test_refund_requires_post(self):
        sale = self.make_sale()
        response = self.client.get(reverse("sales:refund", args=[sale.pk]))
        self.assertEqual(response.status_code, 405)

    def test_owner_sees_refund_reason_in_sales_records(self):
        sale = self.make_sale(customer="Ana Dela Cruz")
        refund_transaction(
            transaction_id=sale.pk,
            reason="Defective item returned",
            user=login_as(self.client, "cashier"),
        )

        login_as(self.client, "admin")
        history = self.client.get(reverse("sales:index"), {"status": "refunded"})
        self.assertEqual(history.status_code, 200)
        self.assertContains(history, "Defective item returned")

        receipt = self.client.get(reverse("sales:receipt", args=[sale.pk]))
        self.assertContains(receipt, "Refunded")
        self.assertContains(receipt, "Defective item returned")
        self.assertContains(receipt, "Refunded by cashier")

        export = self.client.get(reverse("sales:export"), {"status": "refunded"})
        body = export.content.decode("utf-8")
        self.assertIn("Refund Reason", body)
        self.assertIn("Defective item returned", body)
        self.assertIn("Refunded", body)

    def test_refund_nav_link_is_cashier_only(self):
        self.assertContains(
            self.client.get(reverse("sales:index")),
            f'href="{reverse("sales:refunds")}"',
        )
        admin_client = self.client_class()
        login_as(admin_client, "admin")
        self.assertNotContains(
            admin_client.get(reverse("dashboard:index")),
            f'href="{reverse("sales:refunds")}"',
        )

    def test_admin_cannot_open_refund_desk_or_process_refunds(self):
        sale = self.make_sale()
        admin_client = self.client_class()
        login_as(admin_client, "admin")
        response = admin_client.get(reverse("sales:refunds"))
        self.assertRedirects(response, reverse("dashboard:index"))
        response = admin_client.post(
            reverse("sales:refund", args=[sale.pk]),
            {"reason": "Owner should not do this"},
        )
        self.assertRedirects(response, reverse("dashboard:index"))
        sale.refresh_from_db()
        self.assertEqual(sale.status, Transaction.Status.PAID)
        self.assertEqual(sale.refund_reason, "")
