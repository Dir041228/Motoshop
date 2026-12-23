"""Cashier / POS views: product search, session cart and checkout."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseRedirect
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.core.formatting import format_money
from apps.inventory.models import Category, Product
from apps.inventory.services import category_key, product_display_icon
from apps.sales.models import Transaction
from apps.sales.services import CheckoutError, checkout
from apps.shop_settings.models import ShopSettings

from . import services

PAYMENT_METHOD_OPTIONS = [
    {"value": Transaction.PaymentMethod.CASH, "label": "Cash"},
    {"value": Transaction.PaymentMethod.CARD, "label": "Card"},
    {"value": Transaction.PaymentMethod.TRANSFER, "label": "Mobile / Bank Transfer"},
]


def _redirect_to_pos():
    return HttpResponseRedirect(reverse("cashier:index"))


def _parse_int(value, default=None):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _product_cards(products, currency):
    cards = []
    for product in products:
        if product.stock_quantity <= 0:
            stock_state = "out"
            stock_text = "Out of stock"
        elif product.is_low_stock:
            stock_state = "low"
            stock_text = f"{product.stock_quantity} in stock"
        else:
            stock_state = "ok"
            stock_text = f"{product.stock_quantity} in stock"
        cards.append(
            {
                "id": product.pk,
                "name": product.name,
                "sku": product.sku,
                "category": product.category.name,
                "category_key": category_key(product.category),
                "icon": product_display_icon(product),
                "price": format_money(product.price, currency),
                "stock_text": stock_text,
                "stock_state": stock_state,
                "available": stock_state != "out",
            }
        )
    return cards


@login_required
def index(request):
    settings_row = ShopSettings.load()
    currency = settings_row.currency

    q = (request.GET.get("q") or "").strip()
    category = (request.GET.get("category") or "").strip()
    if category == "all":
        category = ""

    active_categories = list(Category.objects.filter(is_active=True).order_by("name"))
    products = Product.objects.filter(is_active=True).select_related("category")
    if q:
        from django.db.models import Q

        products = products.filter(Q(name__icontains=q) | Q(sku__icontains=q))
    if category:
        products = products.filter(category__slug=category)
    products = products.order_by("name", "id")

    categories = [{"key": "all", "label": "All products"}] + [
        {"key": c.slug, "label": c.name} for c in active_categories
    ]

    context = {
        "page_title": "Cashier / POS",
        "page_subtitle": "Select products, build the cart and complete the sale.",
        "search_query": q,
        "active_category": category,
        "categories": categories,
        "products": _product_cards(products, currency),
        "cart": services.build_cart_context(request, settings_row),
        "customer_name": services.get_customer_name(request),
        "payment_method_options": PAYMENT_METHOD_OPTIONS,
        "currency": currency,
    }
    return render(request, "cashier/index.html", context)


@login_required
@require_POST
def cart_add(request):
    product_id = _parse_int(request.POST.get("product_id"))
    quantity = _parse_int(request.POST.get("quantity"), 1)
    if product_id is None:
        messages.error(request, "Choose a product to add.")
        return _redirect_to_pos()
    error = services.add_to_cart(request, product_id, quantity or 0)
    if error:
        messages.error(request, error)
    else:
        messages.success(request, "Item added to the cart.")
    return _redirect_to_pos()


@login_required
@require_POST
def cart_update(request):
    product_id = _parse_int(request.POST.get("product_id"))
    quantity = _parse_int(request.POST.get("quantity"))
    if product_id is None or quantity is None:
        messages.error(request, "Invalid quantity.")
        return _redirect_to_pos()
    error = services.update_cart_item(request, product_id, quantity)
    if error:
        messages.error(request, error)
    return _redirect_to_pos()


@login_required
@require_POST
def cart_remove(request):
    product_id = _parse_int(request.POST.get("product_id"))
    if product_id is not None:
        services.remove_cart_item(request, product_id)
        messages.info(request, "Item removed from the cart.")
    return _redirect_to_pos()


@login_required
@require_POST
def cart_clear(request):
    services.clear_cart(request)
    messages.info(request, "Cart cleared. No stock was changed.")
    return _redirect_to_pos()


@login_required
@require_POST
def checkout_view(request):
    """Complete the sale from the server-side cart."""
    settings_row = ShopSettings.load()
    customer_name = (request.POST.get("customer_name") or "").strip()[:100]
    payment_method = request.POST.get("payment_method") or Transaction.PaymentMethod.CASH
    raw_tendered = (request.POST.get("amount_tendered") or "").strip()
    amount_tendered = raw_tendered if raw_tendered != "" else None

    services.save_customer_name(request, customer_name)
    cart_items = services.get_cart_items(request)
    if not cart_items:
        messages.error(request, "Your cart is empty.")
        return _redirect_to_pos()

    cashier = request.user if request.user.is_authenticated else None
    try:
        sale = checkout(
            items=cart_items,
            amount_tendered=amount_tendered,
            payment_method=payment_method,
            customer_name=customer_name,
            cashier=cashier,
        )
    except CheckoutError as error:
        messages.error(request, str(error))
        return _redirect_to_pos()
    except Exception:
        messages.error(request, "The sale could not be completed. Nothing was saved.")
        return _redirect_to_pos()

    services.clear_cart(request)
    change_text = format_money(sale.change, settings_row.currency)
    messages.success(
        request,
        f"Sale {sale.receipt_number} completed. Change: {change_text}.",
    )
    return HttpResponseRedirect(reverse("sales:receipt", args=[sale.pk]))
