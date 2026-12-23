"""Inventory views: list, search/filter, create/edit, archive and stock adjust."""

from decimal import Decimal

from django.contrib import messages
from django.db import transaction
from django.db.models import F, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.core.formatting import format_money
from apps.core.pagination import build_pagination, paginate
from apps.core.roles import admin_required
from apps.shop_settings.models import ShopSettings

from .forms import ProductForm, StockAdjustmentForm
from .models import Category, Product, StockMovement
from .services import (
    StockAdjustmentError,
    adjust_stock,
    category_key,
    product_display_icon,
)

STOCK_STATUS_OPTIONS = [
    {"value": "", "label": "All stock levels"},
    {"value": "in_stock", "label": "In stock"},
    {"value": "low_stock", "label": "Low stock"},
    {"value": "out_of_stock", "label": "Out of stock"},
]

STATUS_VARIANTS = {
    "in_stock": "success",
    "low_stock": "warning",
    "out_of_stock": "danger",
}


def _product_rows(products, currency):
    rows = []
    for product in products:
        rows.append(
            {
                "id": product.pk,
                "name": product.name,
                "sku": product.sku,
                "brand": product.brand,
                "category": product.category.name,
                "category_key": category_key(product.category),
                "category_id": product.category_id,
                "icon": product_display_icon(product),
                "price": format_money(product.price, currency),
                "raw_price": product.price,
                "stock": product.stock_quantity,
                "unit": product.unit,
                "reorder_level": product.reorder_level,
                "status_label": product.stock_status_label,
                "status_variant": STATUS_VARIANTS[product.stock_status],
                # Values for the shared edit dialog (filled by page JavaScript).
                "cost_price": product.cost_price,
                "description": product.description,
            }
        )
    return rows


def _stats(products_qs, currency):
    total_products = products_qs.count()
    stock_value = sum(
        (
            price * stock
            for price, stock in products_qs.values_list("price", "stock_quantity")
        ),
        Decimal("0.00"),
    )
    low_stock_count = products_qs.filter(stock_quantity__lte=F("reorder_level")).count()
    out_of_stock_count = products_qs.filter(stock_quantity=0).count()
    return [
        {
            "label": "Total Products",
            "value": str(total_products),
            "icon": "package",
            "tone": "sky",
            "trend": "3 categories",
            "trend_direction": "neutral",
            "hint": "Parts, accessories and engine oils",
        },
        {
            "label": "Stock Value",
            "value": format_money(stock_value, currency),
            "icon": "wallet",
            "tone": "brand",
            "trend": "At selling price",
            "trend_direction": "neutral",
            "hint": "Estimated value of items on hand",
        },
        {
            "label": "Low Stock Items",
            "value": str(low_stock_count),
            "icon": "triangle-alert",
            "tone": "amber",
            "trend": "Reorder soon",
            "trend_direction": "warning",
            "hint": "At or below their reorder level",
        },
        {
            "label": "Out of Stock",
            "value": str(out_of_stock_count),
            "icon": "circle-alert",
            "tone": "rose",
            "trend": "Unavailable",
            "trend_direction": "neutral",
            "hint": "Cannot be sold in the cashier",
        },
    ]


def _page_context(
    request,
    *,
    form=None,
    stock_form=None,
    open_modal="",
    product_form_action="",
    stock_form_action="",
    stock_selected_product="",
):
    settings_row = ShopSettings.load()
    currency = settings_row.currency

    active_products = Product.objects.filter(is_active=True)
    all_products = active_products.select_related("category")

    q = (request.GET.get("q") or "").strip()
    category = (request.GET.get("category") or "").strip()
    status = (request.GET.get("status") or "").strip()
    if status not in {"in_stock", "low_stock", "out_of_stock"}:
        status = ""

    filtered = all_products
    if q:
        filtered = filtered.filter(Q(name__icontains=q) | Q(sku__icontains=q))
    if category:
        filtered = filtered.filter(category__slug=category)
    if status == "in_stock":
        filtered = filtered.filter(stock_quantity__gt=F("reorder_level")).filter(
            stock_quantity__gt=0
        )
    elif status == "low_stock":
        filtered = filtered.filter(stock_quantity__lte=F("reorder_level")).filter(
            stock_quantity__gt=0
        )
    elif status == "out_of_stock":
        filtered = filtered.filter(stock_quantity=0)

    filtered = filtered.order_by("name", "id")
    page_obj = paginate(filtered, request.GET.get("page"), settings_row.page_size)
    pagination = build_pagination(page_obj, request.GET, "products")

    categories = list(Category.objects.filter(is_active=True).order_by("name"))
    category_filter_options = [{"value": "", "label": "All categories"}] + [
        {"value": c.slug, "label": c.name} for c in categories
    ]
    stock_product_options = [{"value": "", "label": "Select a product"}] + [
        {"value": p.pk, "label": f"{p.name} · {p.sku}"}
        for p in active_products.order_by("name", "id")
    ]

    context = {
        "page_title": "Inventory",
        "page_subtitle": "Manage motorcycle parts, accessories and engine oils.",
        "stats": _stats(active_products, currency),
        "products": _product_rows(page_obj.object_list, currency),
        "filters": {"q": q, "category": category, "status": status},
        "category_filter_options": category_filter_options,
        "stock_status_options": STOCK_STATUS_OPTIONS,
        "stock_product_options": stock_product_options,
        "pagination": pagination,
        "form": form if form is not None else ProductForm(),
        "stock_form": stock_form if stock_form is not None else StockAdjustmentForm(),
        "open_modal": open_modal,
        "product_form_action": product_form_action or reverse("inventory:product_create"),
        "stock_form_action": stock_form_action,
        "stock_selected_product": stock_selected_product,
        "product_create_url": reverse("inventory:product_create"),
    }
    return context


@admin_required
def index(request):
    return render(request, "inventory/index.html", _page_context(request))


@admin_required
def product_create(request):
    product_form_action = reverse("inventory:product_create")
    if request.method != "POST":
        return redirect("inventory:index")

    form = ProductForm(request.POST)
    if not form.is_valid():
        context = _page_context(
            request,
            form=form,
            open_modal="product-modal",
            product_form_action=product_form_action,
        )
        return render(request, "inventory/index.html", context)

    with transaction.atomic():
        product = form.save()
        if product.stock_quantity > 0:
            StockMovement.objects.create(
                product=product,
                adjustment_type=StockMovement.AdjustmentType.IN,
                quantity=product.stock_quantity,
                stock_before=0,
                stock_after=product.stock_quantity,
                reason="Opening stock",
                created_by=request.user if request.user.is_authenticated else None,
            )
    messages.success(request, f"Product “{product.name}” added.")
    return redirect("inventory:index")


@admin_required
@require_POST
def product_edit(request, pk):
    product = get_object_or_404(Product, pk=pk, is_active=True)
    product_form_action = reverse("inventory:product_edit", args=[product.pk])
    # Remember stock before the form touches the instance (stock is not editable here).
    original_stock = product.stock_quantity
    form = ProductForm(request.POST, instance=product)
    if not form.is_valid():
        context = _page_context(
            request,
            form=form,
            open_modal="product-modal",
            product_form_action=product_form_action,
        )
        return render(request, "inventory/index.html", context)

    # Stock changes always go through the stock adjustment flow.
    updated = form.save(commit=False)
    updated.stock_quantity = original_stock
    updated.save()
    messages.success(request, f"Product “{updated.name}” updated.")
    return redirect("inventory:index")


@admin_required
@require_POST
def product_delete(request, pk):
    product = get_object_or_404(Product, pk=pk, is_active=True)
    product.is_active = False
    product.save(update_fields=["is_active", "updated_at"])
    messages.success(request, f"Product “{product.name}” archived.")
    return redirect("inventory:index")


@admin_required
@require_POST
def stock_adjust(request, pk):
    product = get_object_or_404(Product, pk=pk)
    stock_form_action = reverse("inventory:stock_adjust", args=[product.pk])
    form = StockAdjustmentForm(request.POST)
    if not form.is_valid():
        context = _page_context(
            request,
            stock_form=form,
            open_modal="stock-modal",
            stock_form_action=stock_form_action,
            stock_selected_product=product.pk,
        )
        return render(request, "inventory/index.html", context)

    try:
        _, before, after = adjust_stock(
            product_id=product.pk,
            adjustment_type=form.cleaned_data["adjustment_type"],
            quantity=form.cleaned_data["quantity"],
            reason=form.cleaned_data["reason"],
            user=request.user,
        )
    except (StockAdjustmentError, Product.DoesNotExist) as error:
        form.add_error(None, str(error))
        context = _page_context(
            request,
            stock_form=form,
            open_modal="stock-modal",
            stock_form_action=stock_form_action,
            stock_selected_product=product.pk,
        )
        return render(request, "inventory/index.html", context)

    sign = "+" if form.cleaned_data["adjustment_type"] == "in" else "−"
    messages.success(
        request,
        f"Stock adjusted for {product.name}: {sign}{form.cleaned_data['quantity']} (now {after}).",
    )
    return redirect("inventory:index")
