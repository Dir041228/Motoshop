"""Inventory models: categories, products and stock movements.

Money values use Decimal with two decimal places. Stock can never be negative:
the model exposes a database check constraint, and every stock change writes a
StockMovement row so adjustments stay separate from sales.
"""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q


class Category(models.Model):
    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=80, unique=True)
    icon = models.CharField(max_length=40, blank=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"

    def __str__(self) -> str:
        return self.name


class ProductQuerySet(models.QuerySet):
    def low_stock(self):
        """Products at or below their reorder level (includes out of stock)."""
        return self.filter(stock_quantity__lte=F("reorder_level"))


class Product(models.Model):
    class Unit(models.TextChoices):
        PCS = "pcs", "Pieces (pcs)"
        BOTTLES = "bottles", "Bottles"
        PAIRS = "pairs", "Pairs"
        SETS = "sets", "Sets"
        LITERS = "liters", "Liters"

    name = models.CharField(max_length=150)
    sku = models.CharField(max_length=40, unique=True)
    brand = models.CharField(max_length=80, blank=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products")
    cost_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    stock_quantity = models.PositiveIntegerField(default=0)
    reorder_level = models.PositiveIntegerField(default=0)
    unit = models.CharField(max_length=10, choices=Unit.choices, default=Unit.PCS)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ProductQuerySet.as_manager()

    class Meta:
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(condition=Q(price__gt=0), name="product_price_positive"),
            models.CheckConstraint(
                condition=Q(cost_price__gte=0), name="product_cost_price_non_negative"
            ),
            models.CheckConstraint(
                condition=Q(stock_quantity__gte=0), name="product_stock_non_negative"
            ),
            models.CheckConstraint(
                condition=Q(reorder_level__gte=0),
                name="product_reorder_level_non_negative",
            ),
        ]

    def save(self, *args, **kwargs):
        self.sku = (self.sku or "").strip().upper()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.name} ({self.sku})"

    @property
    def is_out_of_stock(self) -> bool:
        return self.stock_quantity <= 0

    @property
    def is_low_stock(self) -> bool:
        """True when stock is at or below the minimum level (boundary included)."""
        return self.stock_quantity <= self.reorder_level

    @property
    def stock_status(self) -> str:
        """One shared stock status for every page: out_of_stock / low_stock / in_stock."""
        if self.is_out_of_stock:
            return "out_of_stock"
        if self.is_low_stock:
            return "low_stock"
        return "in_stock"

    @property
    def stock_status_label(self) -> str:
        return {
            "out_of_stock": "Out of Stock",
            "low_stock": "Low Stock",
            "in_stock": "In Stock",
        }[self.stock_status]


class StockMovement(models.Model):
    """Audit record for every manual stock adjustment (and sale deduction)."""

    class AdjustmentType(models.TextChoices):
        IN = "in", "Stock in"
        OUT = "out", "Stock out"

    product = models.ForeignKey(
        Product, on_delete=models.PROTECT, related_name="stock_movements"
    )
    adjustment_type = models.CharField(max_length=3, choices=AdjustmentType.choices)
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    stock_before = models.PositiveIntegerField()
    stock_after = models.PositiveIntegerField()
    reason = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="stock_movements",
    )

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gt=0), name="stock_movement_quantity_positive"
            ),
            models.CheckConstraint(
                condition=Q(stock_after__gte=0),
                name="stock_movement_stock_after_non_negative",
            ),
        ]

    def __str__(self) -> str:
        sign = "-" if self.adjustment_type == self.AdjustmentType.OUT else "+"
        return f"{self.product.sku} {sign}{self.quantity}"
