from django.apps import AppConfig


class ShopSettingsConfig(AppConfig):
    """Shop profile and preferences. Named shop_settings to avoid clashing with django.conf.settings."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.shop_settings"
    label = "shop_settings"
    verbose_name = "Shop Settings"
