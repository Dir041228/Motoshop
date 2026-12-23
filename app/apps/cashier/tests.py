"""View tests for POS search, the session cart and checkout."""

from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.core.testutils import login_as
from apps.inventory.models import Category, Product
from apps.sales.models import Transaction, TransactionItem

from .services import CART_SESSION_KEY


class CashierTestCase(TestCase):
    def setUp(self):
        login_as(self.client, "cashier")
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
            stock_quantity=5,
            reorder_level=2,
        )
        self.empty = Product.objects.create(
            name="Oil Filter – Universal",
            sku="FLT-3002",
            category=parts,
            price=Decimal("8.50"),
            stock_quantity=0,
            reorder_level=2,
        )

    def add(self, product, quantity=1, **kwargs):
        return self.client.post(
            reverse("cashier:cart_add"),
            {"product_id": product.pk, "quantity": quantity},
            **kwargs,
        )

    def cart(self):
        return self.client.session.get(CART_SESSION_KEY, {"items": {}})


class PosSearchTests(CashierTestCase):
    def test_pos_page_renders_products_with_currency(self):
        response = self.client.get(reverse("cashier:index"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Brake Pad Set – Front")
        self.assertContains(response, "₱24.50")
        self.assertContains(response, "Out of stock")

    def test_search_by_name_and_sku(self):
        response = self.client.get(reverse("cashier:index"), {"q": "oil 10w"})
        self.assertEqual([p["sku"] for p in response.context["products"]], ["OIL-2004"])
        response = self.client.get(reverse("cashier:index"), {"q": "BRK"})
        self.assertEqual([p["sku"] for p in response.context["products"]], ["BRK-1001"])

    def test_category_filter(self):
        response = self.client.get(reverse("cashier:index"), {"category": "engine-oils"})
        self.assertEqual([p["sku"] for p in response.context["products"]], ["OIL-2004"])


class CartTests(CashierTestCase):
    def test_add_to_cart_builds_totals_from_database(self):
        response = self.add(self.oil, 2)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.cart()["items"], {str(self.oil.pk): 2})

        page = self.client.get(reverse("cashier:index"))
        cart = page.context["cart"]
        self.assertEqual(cart["item_count"], 2)
        self.assertEqual(cart["subtotal"], "₱25.50")
        self.assertEqual(cart["total"], "₱25.50")
        self.assertNotIn("tax", cart)
        self.assertNotContains(page, "Tax")
        self.assertContains(page, "₱25.50")

    def test_add_out_of_stock_product_is_rejected(self):
        response = self.add(self.empty, 1, follow=True)
        self.assertEqual(self.cart().get("items"), {})
        self.assertContains(response, "out of stock")

    def test_add_more_than_available_is_rejected(self):
        response = self.add(self.oil, 6, follow=True)
        self.assertEqual(self.cart().get("items"), {})
        self.assertContains(response, "Only 5 units")

    def test_add_cumulative_quantity_cannot_exceed_stock(self):
        self.add(self.oil, 4)
        response = self.add(self.oil, 2, follow=True)
        self.assertEqual(self.cart()["items"], {str(self.oil.pk): 4})
        self.assertContains(response, "Only 5 units")

    def test_update_quantity_and_zero_removes(self):
        self.add(self.oil, 2)
        self.client.post(
            reverse("cashier:cart_update"),
            {"product_id": self.oil.pk, "quantity": 4},
        )
        self.assertEqual(self.cart()["items"], {str(self.oil.pk): 4})

        response = self.client.post(
            reverse("cashier:cart_update"),
            {"product_id": self.oil.pk, "quantity": 6},
            follow=True,
        )
        self.assertEqual(self.cart()["items"], {str(self.oil.pk): 4})
        self.assertContains(response, "Only 5 units")

        self.client.post(
            reverse("cashier:cart_update"),
            {"product_id": self.oil.pk, "quantity": 0},
        )
        self.assertEqual(self.cart()["items"], {})

    def test_remove_item(self):
        self.add(self.oil, 2)
        self.add(self.brake, 1)
        self.client.post(reverse("cashier:cart_remove"), {"product_id": self.oil.pk})
        self.assertEqual(self.cart()["items"], {str(self.brake.pk): 1})

    def test_clear_cart_does_not_change_stock(self):
        self.add(self.oil, 2)
        response = self.client.post(reverse("cashier:cart_clear"), follow=True)
        self.assertEqual(self.cart().get("items"), {})
        self.oil.refresh_from_db()
        self.assertEqual(self.oil.stock_quantity, 5)
        self.assertEqual(Transaction.objects.count(), 0)
        self.assertContains(response, "No stock was changed")

    def test_cart_get_endpoints_are_rejected(self):
        for name in ("cart_add", "cart_update", "cart_remove", "cart_clear", "checkout"):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(f"cashier:{name}")).status_code, 405)


class CheckoutViewTests(CashierTestCase):
    def test_checkout_success_saves_sale_clears_cart_and_shows_receipt(self):
        self.add(self.oil, 4)
        self.add(self.brake, 1)
        response = self.client.post(
            reverse("cashier:checkout"),
            {
                "customer_name": "Marco Reyes",
                "payment_method": "cash",
                "amount_tendered": "100.00",
            },
            follow=True,
        )
        sale = Transaction.objects.get()
        self.assertEqual(sale.total, Decimal("75.50"))
        self.assertEqual(sale.change, Decimal("24.50"))
        self.assertEqual(sale.customer_name, "Marco Reyes")
        self.assertEqual(sale.items.count(), 2)
        self.assertEqual(self.cart().get("items"), {})
        self.assertEqual(response.redirect_chain[-1][0], reverse("sales:receipt", args=[sale.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, sale.receipt_number)
        self.assertContains(response, "Marco Reyes")
        self.oil.refresh_from_db()
        self.brake.refresh_from_db()
        self.assertEqual(self.oil.stock_quantity, 1)
        self.assertEqual(self.brake.stock_quantity, 9)

    def test_checkout_rejects_insufficient_payment_and_keeps_cart(self):
        self.add(self.oil, 4)
        response = self.client.post(
            reverse("cashier:checkout"),
            {"payment_method": "cash", "amount_tendered": "10.00"},
            follow=True,
        )
        self.assertEqual(Transaction.objects.count(), 0)
        self.assertEqual(self.cart()["items"], {str(self.oil.pk): 4})
        self.oil.refresh_from_db()
        self.assertEqual(self.oil.stock_quantity, 5)
        self.assertContains(response, "Insufficient payment")

    def test_checkout_cash_requires_amount(self):
        self.add(self.oil, 1)
        response = self.client.post(
            reverse("cashier:checkout"),
            {"payment_method": "cash", "amount_tendered": ""},
            follow=True,
        )
        self.assertEqual(Transaction.objects.count(), 0)
        self.assertContains(response, "Enter the cash received")

    def test_checkout_rejects_insufficient_stock_and_keeps_inventory(self):
        self.add(self.oil, 4)
        # Stock drops after the item was added to the cart.
        Product.objects.filter(pk=self.oil.pk).update(stock_quantity=2)
        response = self.client.post(
            reverse("cashier:checkout"),
            {"payment_method": "cash", "amount_tendered": "100.00"},
            follow=True,
        )
        self.assertEqual(Transaction.objects.count(), 0)
        self.assertEqual(TransactionItem.objects.count(), 0)
        self.assertEqual(self.cart()["items"], {str(self.oil.pk): 4})
        self.oil.refresh_from_db()
        self.assertEqual(self.oil.stock_quantity, 2)
        self.assertContains(response, "Insufficient stock")

    def test_checkout_card_without_amount_uses_total(self):
        self.add(self.brake, 1)
        response = self.client.post(
            reverse("cashier:checkout"),
            {"payment_method": "card", "amount_tendered": ""},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        sale = Transaction.objects.get()
        self.assertEqual(sale.payment_method, "card")
        self.assertEqual(sale.amount_tendered, sale.total)
        self.assertEqual(sale.change, Decimal("0.00"))

    def test_checkout_empty_cart_is_rejected(self):
        response = self.client.post(
            reverse("cashier:checkout"),
            {"payment_method": "cash", "amount_tendered": "100.00"},
            follow=True,
        )
        self.assertEqual(Transaction.objects.count(), 0)
        self.assertContains(response, "cart is empty")

    def test_checkout_ignores_client_submitted_prices_and_totals(self):
        self.add(self.oil, 1)
        self.client.post(
            reverse("cashier:checkout"),
            {
                "payment_method": "cash",
                "amount_tendered": "100.00",
                "amount_due": "0.01",
                "price": "0.01",
                "total": "0.01",
            },
        )
        sale = Transaction.objects.get()
        self.assertEqual(sale.subtotal, Decimal("12.75"))
        self.assertEqual(sale.total, Decimal("12.75"))
