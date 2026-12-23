from django.apps import AppConfig


class UserManagementConfig(AppConfig):
    """Admin-managed cashier accounts for the POS."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.user_management"
    label = "user_management"
    verbose_name = "User Management"
