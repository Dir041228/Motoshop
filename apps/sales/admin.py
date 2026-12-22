from django.contrib import admin

from .models import Transaction, TransactionItem


class TransactionItemInline(admin.TabularInline):
    model = TransactionItem
    extra = 0
    readonly_fields = ("product_name", "sku", "unit_price", "quantity", "line_total")


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = (
        "receipt_number",
        "created_at",
        "customer_name",
        "payment_method",
        "status",
        "total",
        "change",
    )
    list_filter = ("status", "payment_method")
    search_fields = ("receipt_number", "customer_name")
    readonly_fields = ("receipt_number", "created_at")
    inlines = [TransactionItemInline]
