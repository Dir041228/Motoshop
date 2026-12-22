"""Server-side session cart for the Cashier / POS page.

The session stores only product ids and quantities plus the customer name.
Names, prices, stock and totals are always rebuilt from the database.
"""

from decimal import Decimal

from apps.core.formatting import format_money, quantize_money
from apps.inventory.models import Product
from apps.inventory.services import category_key, product_display_icon

CART_SESSION_KEY = "pos_cart"
MAX_CUSTOMER_NAME = 100


def _load(request):
    data = request.session.get(CART_SESSION_KEY) or {}
    items = {}
    for key, value in (data.get("items") or {}).items():
        try:
            product_id = int(key)
            quantity = int(value)
        except (TypeError, ValueError):
            continue
        if quantity > 0:
            items[product_id] = quantity
    return {"items": items, "customer_name": data.get("customer_name", "")}


def _save(request, cart):
    request.session[CART_SESSION_KEY] = {
        "items": {str(pid): qty for pid, qty in cart["items"].items()},
        "customer_name": cart.get("customer_name", ""),
    }
    request.session.modified = True


def add_to_cart(request, product_id: int, quantity: int = 1):
    """Add units to the session cart. Returns an error string or ``None``."""
    if quantity is None or quantity < 1:
        return "Quantity must be at least 1."
    try:
        product = Product.objects.get(pk=product_id, is_active=True)
    except Product.DoesNotExist:
        return "That product is no longer available."
    if product.stock_quantity <= 0:
        return f"{product.name} is out of stock."
    cart = _load(request)
    new_quantity = cart["items"].get(product.pk, 0) + quantity
    if new_quantity > product.stock_quantity:
        return (
            f"Only {product.stock_quantity} units of {product.name} are in stock."
        )
    cart["items"][product.pk] = new_quantity
    _save(request, cart)
    return None


def update_cart_item(request, product_id: int, quantity: int):
    """Set a cart line quantity. Zero removes the line. Returns an error or None."""
    if quantity is None or quantity < 0:
        return "Quantity cannot be negative."
    cart = _load(request)
    if product_id not in cart["items"]:
        return "That product is not in the cart."
    if quantity == 0:
        cart["items"].pop(product_id, None)
        _save(request, cart)
        return None
    try:
        product = Product.objects.get(pk=product_id, is_active=True)
    except Product.DoesNotExist:
        cart["items"].pop(product_id, None)
        _save(request, cart)
        return "That product is no longer available."
    if quantity > product.stock_quantity:
        return f"Only {product.stock_quantity} units of {product.name} are in stock."
    cart["items"][product_id] = quantity
    _save(request, cart)
    return None


def remove_cart_item(request, product_id: int):
    cart = _load(request)
    cart["items"].pop(product_id, None)
    _save(request, cart)


def clear_cart(request):
    request.session.pop(CART_SESSION_KEY, None)
    request.session.modified = True


def get_cart_items(request):
    """Return [(product_id, quantity)] from the session cart."""
    cart = _load(request)
    return list(cart["items"].items())


def get_customer_name(request) -> str:
    return _load(request).get("customer_name", "")


def save_customer_name(request, customer_name: str):
    cart = _load(request)
    cart["customer_name"] = (customer_name or "").strip()[:MAX_CUSTOMER_NAME]
    _save(request, cart)


def build_cart_context(request, settings_row) -> dict:
    """Rebuild the cart from current database rows. Never trusts client values."""
    currency = settings_row.currency
    cart = _load(request)
    product_ids = list(cart["items"].keys())
    products = {
        p.pk: p
        for p in Product.objects.filter(pk__in=product_ids, is_active=True).select_related(
            "category"
        )
    }

    lines = []
    item_count = 0
    subtotal = Decimal("0.00")
    for product_id in product_ids:
        product = products.get(product_id)
        if product is None:
            continue
        quantity = cart["items"][product_id]
        unit_price = product.price
        line_total = quantize_money(unit_price * quantity)
        subtotal += line_total
        item_count += quantity
        lines.append(
            {
                "product_id": product.pk,
                "name": product.name,
                "sku": product.sku,
                "category": product.category.name,
                "category_key": category_key(product.category),
                "icon": product_display_icon(product),
                "unit_price": format_money(unit_price, currency),
                "quantity": quantity,
                "line_total": format_money(line_total, currency),
                "stock": product.stock_quantity,
            }
        )

    rate = settings_row.tax_rate
    tax = quantize_money((subtotal) * rate)
    total = quantize_money(subtotal + tax)
    percent = (rate * Decimal("100")).normalize()
    tax_percent = format(percent, "f")

    return {
        "items": lines,
        "item_count": item_count,
        "subtotal": format_money(subtotal, currency),
        "discount": format_money(Decimal("0.00"), currency),
        "tax": format_money(tax, currency),
        "tax_percent": tax_percent,
        "total": format_money(total, currency),
    }
