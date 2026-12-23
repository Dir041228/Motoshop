from django.apps import AppConfig


class CoreConfig(AppConfig):
    """Shared presentation helpers (template tags, icon set). No business logic."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.core"
    label = "core"
    verbose_name = "Core UI"
