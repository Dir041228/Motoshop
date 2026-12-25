"""Checkout service: the single place where a sale is validated and saved.

All validation, price lookup, stock deduction, transaction saving and change
calculation run on the server inside one atomic database transaction. The
client only sends product ids, quantities and the cash received.
"""

from collections import Counter
from decimal import Decimal, InvalidOperation

from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone

from apps.core.formatting import quantize_money
from apps.inventory.models import Product, StockMovement

from .models import Transaction, TransactionItem


class CheckoutError(Exception):
    """Base class for all rejected checkouts."""


class EmptyCartError(CheckoutError):
    pass


class InvalidQuantityError(CheckoutError):
    pass


class ProductUnavailableError(CheckoutError):
    pass


class InsufficientStockError(CheckoutError):
    pass


class InvalidDiscountError(CheckoutError):
    pass


class InvalidPaymentError(CheckoutError):
    pass


class RefundError(Exception):
    """Raised when a transaction cannot be refunded."""


def _to_decimal(value, field_name: str) -> Decimal:
    if isinstance(value, float):
        value = str(value)
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise CheckoutError(f"{field_name} is not a valid amount.")
    if not result.is_finite():
        raise CheckoutError(f"{field_name} is not a valid amount.")
    return result


def _normalize_items(items) -> Counter:
    """Turn the submitted cart into {product_id: total_quantity}."""
    quantities: Counter = Counter()
    if items is None:
        return quantities
    for entry in items:
        if isinstance(entry, dict):
            product_id = entry.get("product_id", entry.get("product"))
            quantity = entry.get("quantity")
        else:
            try:
                product_id, quantity = entry
            except (TypeError, ValueError):
                raise InvalidQuantityError("Each cart line needs a product and quantity.")
        try:
            product_id = int(product_id)
        except (TypeError, ValueError):
            raise ProductUnavailableError("One or more cart items are invalid.")
        if isinstance(quantity, bool) or not isinstance(quantity, int):
            raise InvalidQuantityError("Quantities must be whole numbers.")
        if quantity <= 0:
            raise InvalidQuantityError("Quantities must be at least 1.")
        quantities[product_id] += quantity
    return quantities


def _next_receipt_number(year: int) -> str:
    prefix = f"TX-{year}-"
    latest = (
        Transaction.objects.filter(receipt_number__startswith=prefix)
        .order_by("-id")
        .first()
    )
    if latest is None:
        sequence = 1
    else:
        try:
            sequence = int(latest.receipt_number.rsplit("-", 1)[1]) + 1
        except (IndexError, ValueError):
            sequence = Transaction.objects.filter(receipt_number__startswith=prefix).count() + 1
    return f"{prefix}{sequence:04d}"


@transaction.atomic
def checkout(
    *,
    items,
    amount_tendered=None,
    payment_method: str = Transaction.PaymentMethod.CASH,
    discount=Decimal("0.00"),
    customer_name: str = "",
    cashier=None,
) -> Transaction:
    """Validate and complete a sale, then return the saved Transaction.

    Raises a CheckoutError subclass when any rule fails. On failure nothing is
    saved and inventory is not changed (the atomic block rolls back).
    """
    payment_method = payment_method or Transaction.PaymentMethod.CASH
    if payment_method not in Transaction.PaymentMethod.values:
        raise InvalidPaymentError("Choose a valid payment method.")

    quantity_map = _normalize_items(items)
    if not quantity_map:
        raise EmptyCartError("The cart is empty.")

    discount = quantize_money(_to_decimal(discount, "Discount"))
    if discount < 0:
        raise InvalidDiscountError("Discount cannot be negative.")

    rate = Decimal("0.0000")

    products = {
        product.pk: product
        for product in Product.objects.filter(pk__in=quantity_map.keys()).order_by("pk")
    }
    missing = set(quantity_map) - set(products)
    if missing:
        raise ProductUnavailableError("One or more products no longer exist.")

    lines = []
    subtotal = Decimal("0.00")
    for product in products.values():
        quantity = quantity_map[product.pk]
        if not product.is_active:
            raise ProductUnavailableError(f"{product.name} is not available for sale.")
        if product.stock_quantity < quantity:
            raise InsufficientStockError(
                f"Insufficient stock for {product.name}. "
                f"Available: {product.stock_quantity}, requested: {quantity}."
            )
        unit_price = product.price
        line_total = quantize_money(unit_price * quantity)
        subtotal += line_total
        lines.append(
            {"product": product, "quantity": quantity, "unit_price": unit_price, "line_total": line_total}
        )

    if discount > subtotal:
        raise InvalidDiscountError("Discount cannot be more than the subtotal.")

    tax = Decimal("0.00")
    total = quantize_money(subtotal - discount)

    if amount_tendered is None:
        if payment_method == Transaction.PaymentMethod.CASH:
            raise InvalidPaymentError("Enter the cash received.")
        tendered = total
    else:
        tendered = quantize_money(_to_decimal(amount_tendered, "Amount received"))
        if tendered < total:
            raise InvalidPaymentError(
                f"Insufficient payment. Total due: {quantize_money(total)}, "
                f"received: {tendered}."
            )
    change = quantize_money(tendered - total)

    year = timezone.localdate().year
    sale = None
    for attempt in range(5):
        receipt_number = _next_receipt_number(year)
        try:
            with transaction.atomic():
                sale = Transaction.objects.create(
                    receipt_number=receipt_number,
                    cashier=cashier,
                    customer_name=(customer_name or "").strip(),
                    payment_method=payment_method,
                    status=Transaction.Status.PAID,
                    subtotal=quantize_money(subtotal),
                    discount=discount,
                    tax_rate=rate,
                    tax=tax,
                    total=total,
                    amount_tendered=tendered,
                    change=change,
                )
            break
        except IntegrityError:
            if attempt == 4:
                raise

    TransactionItem.objects.bulk_create(
        [
            TransactionItem(
                transaction=sale,
                product=line["product"],
                product_name=line["product"].name,
                sku=line["product"].sku,
                unit_price=line["unit_price"],
                quantity=line["quantity"],
                line_total=line["line_total"],
            )
            for line in lines
        ]
    )

    for line in lines:
        product = line["product"]
        quantity = line["quantity"]
        stock_before = product.stock_quantity
        updated = Product.objects.filter(
            pk=product.pk, stock_quantity__gte=quantity, is_active=True
        ).update(stock_quantity=F("stock_quantity") - quantity)
        if updated != 1:
            raise InsufficientStockError(
                f"Insufficient stock for {product.name}."
            )
        StockMovement.objects.create(
            product=product,
            adjustment_type=StockMovement.AdjustmentType.OUT,
            quantity=quantity,
            stock_before=stock_before,
            stock_after=stock_before - quantity,
            reason=f"Sale {sale.receipt_number}",
            created_by=cashier,
        )

    return sale


@transaction.atomic
def refund_transaction(*, transaction_id, reason: str, user=None) -> Transaction:
    """Mark a paid sale as refunded, record the reason and return items to stock.

    Raises ``RefundError`` when the sale cannot be refunded (missing reason,
    already refunded, or not paid). Nothing is changed on failure.
    """
    reason = (reason or "").strip()
    if not reason:
        raise RefundError("Enter a reason for the refund.")
    if len(reason) > 500:
        raise RefundError("Refund reason must be 500 characters or fewer.")

    try:
        sale = (
            Transaction.objects.select_for_update()
            .prefetch_related("items")
            .get(pk=transaction_id)
        )
    except Transaction.DoesNotExist:
        raise RefundError("That transaction no longer exists.")

    if sale.status == Transaction.Status.REFUNDED:
        raise RefundError("This transaction has already been refunded.")
    if sale.status != Transaction.Status.PAID:
        raise RefundError("Only paid transactions can be refunded.")

    for item in sale.items.all():
        product = Product.objects.select_for_update().get(pk=item.product_id)
        stock_before = product.stock_quantity
        product.stock_quantity = stock_before + item.quantity
        product.save(update_fields=["stock_quantity"])
        StockMovement.objects.create(
            product=product,
            adjustment_type=StockMovement.AdjustmentType.IN,
            quantity=item.quantity,
            stock_before=stock_before,
            stock_after=stock_before + item.quantity,
            reason=f"Refund {sale.receipt_number}",
            created_by=user,
        )

    sale.status = Transaction.Status.REFUNDED
    sale.refund_reason = reason
    sale.refunded_at = timezone.now()
    sale.refunded_by = user if getattr(user, "is_authenticated", False) else None
    sale.save(update_fields=["status", "refund_reason", "refunded_at", "refunded_by"])
    return sale
