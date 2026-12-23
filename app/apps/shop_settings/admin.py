from django.contrib import admin

from .models import ShopSettings


@admin.register(ShopSettings)
class ShopSettingsAdmin(admin.ModelAdmin):
    fieldsets = (
        (
            "Shop information",
            {"fields": ("name", "phone", "email", "address", "currency", "receipt_footer")},
        ),
        (
            "Preferences",
            {"fields": ("low_stock_threshold", "page_size", "tax_rate", "last_backup_at")},
        ),
    )

    def has_add_permission(self, request):
        return not ShopSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False
