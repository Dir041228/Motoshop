"""Sales models: transactions and their line items.

Line items store a snapshot of the product name, SKU and unit price at the time
of sale. Editing or renaming a product later never changes past receipts.
"""

from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import F, Q


class Transaction(models.Model):
    class PaymentMethod(models.TextChoices):
        CASH = "cash", "Cash"
        CARD = "card", "Card"
        TRANSFER = "transfer", "Mobile / Bank Transfer"

    class Status(models.TextChoices):
        PAID = "paid", "Paid"
        PENDING = "pending", "Pending"
        REFUNDED = "refunded", "Refunded"

    receipt_number = models.CharField(max_length=30, unique=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    cashier = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="transactions",
    )
    customer_name = models.CharField(max_length=120, blank=True)
    payment_method = models.CharField(
        max_length=10, choices=PaymentMethod.choices, default=PaymentMethod.CASH
    )
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.PAID
    )
    subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    discount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    tax_rate = models.DecimalField(
        max_digits=5, decimal_places=4, default=Decimal("0.0500")
    )
    tax = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    total = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    amount_tendered = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    change = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    refund_reason = models.TextField(blank=True)
    refunded_at = models.DateTimeField(null=True, blank=True)
    refunded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="refunded_transactions",
    )

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(condition=Q(subtotal__gte=0), name="transaction_subtotal_non_negative"),
            models.CheckConstraint(condition=Q(discount__gte=0), name="transaction_discount_non_negative"),
            models.CheckConstraint(condition=Q(tax__gte=0), name="transaction_tax_non_negative"),
            models.CheckConstraint(condition=Q(total__gte=0), name="transaction_total_non_negative"),
            models.CheckConstraint(
                condition=Q(amount_tendered__gte=F("total")),
                name="transaction_tendered_covers_total",
            ),
            models.CheckConstraint(condition=Q(change__gte=0), name="transaction_change_non_negative"),
        ]

    def __str__(self) -> str:
        return self.receipt_number

    @property
    def item_count(self) -> int:
        return sum(item.quantity for item in self.items.all())


class TransactionItem(models.Model):
    transaction = models.ForeignKey(
        Transaction, on_delete=models.CASCADE, related_name="items"
    )
    product = models.ForeignKey(
        "inventory.Product",
        on_delete=models.PROTECT,
        related_name="transaction_items",
    )
    # Snapshot values at the time of sale (must not change with the product).
    product_name = models.CharField(max_length=150)
    sku = models.CharField(max_length=40)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    quantity = models.PositiveIntegerField()
    line_total = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gt=0), name="transaction_item_quantity_positive"
            ),
            models.CheckConstraint(
                condition=Q(unit_price__gte=0),
                name="transaction_item_unit_price_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(line_total__gte=0),
                name="transaction_item_line_total_non_negative",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.product_name} x{self.quantity}"
