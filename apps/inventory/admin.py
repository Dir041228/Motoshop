from django.contrib import admin

from .models import Category, Product, StockMovement


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "is_active")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "sku",
        "brand",
        "category",
        "price",
        "stock_quantity",
        "reorder_level",
        "is_active",
    )
    list_filter = ("category", "is_active")
    search_fields = ("name", "sku", "brand")


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = (
        "product",
        "adjustment_type",
        "quantity",
        "stock_before",
        "stock_after",
        "reason",
        "created_at",
    )
    list_filter = ("adjustment_type",)
    search_fields = ("product__name", "product__sku", "reason")
    readonly_fields = ("created_at",)
