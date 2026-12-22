"""Inventory helpers: category display values and the stock adjustment service."""

from django.db import transaction
from django.db.models import F

from .models import Category, Product, StockMovement

CATEGORY_KEYS = {
    "motorcycle-parts": "parts",
    "engine-oils": "oils",
    "accessories": "accessories",
}

CATEGORY_ICONS = {
    "motorcycle-parts": "wrench",
    "accessories": "tag",
    "engine-oils": "droplet",
}


class StockAdjustmentError(Exception):
    pass


def category_key(category: Category) -> str:
    """Short key used by templates for colours/data attributes."""
    return CATEGORY_KEYS.get(category.slug, category.slug)


def category_icon(category: Category) -> str:
    return category.icon or CATEGORY_ICONS.get(category.slug, "box")


def product_display_icon(product: Product) -> str:
    return category_icon(product.category)


@transaction.atomic
def adjust_stock(*, product_id: int, adjustment_type: str, quantity: int, reason: str = "", user=None):
    """Apply a stock in/out movement atomically. Never lets stock go negative.

    Returns ``(product, stock_before, stock_after)``.
    """
    if adjustment_type not in {StockMovement.AdjustmentType.IN, StockMovement.AdjustmentType.OUT}:
        raise StockAdjustmentError("Choose a valid adjustment type.")
    if quantity is None or quantity < 1:
        raise StockAdjustmentError("Quantity must be at least 1.")
    if adjustment_type == StockMovement.AdjustmentType.OUT and not reason:
        raise StockAdjustmentError("Give a reason for stock out.")

    product = Product.objects.get(pk=product_id)
    if not product.is_active:
        raise StockAdjustmentError("This product is archived and cannot be adjusted.")

    before = product.stock_quantity
    if adjustment_type == StockMovement.AdjustmentType.IN:
        updated = Product.objects.filter(pk=product.pk, is_active=True).update(
            stock_quantity=F("stock_quantity") + quantity
        )
        after = before + quantity
    else:
        if quantity > before:
            raise StockAdjustmentError(
                f"Cannot remove more than the {before} units in stock."
            )
        updated = Product.objects.filter(
            pk=product.pk, is_active=True, stock_quantity__gte=quantity
        ).update(stock_quantity=F("stock_quantity") - quantity)
        if updated != 1:
            raise StockAdjustmentError("Stock changed. Refresh the page and try again.")
        after = before - quantity
    if updated != 1:
        raise StockAdjustmentError("Stock could not be adjusted.")

    StockMovement.objects.create(
        product=product,
        adjustment_type=adjustment_type,
        quantity=quantity,
        stock_before=before,
        stock_after=after,
        reason=reason,
        created_by=user if getattr(user, "is_authenticated", False) else None,
    )
    product.refresh_from_db()
    return product, before, after
