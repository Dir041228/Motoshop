from django.apps import AppConfig
from django.db.models.signals import post_migrate


class CoreConfig(AppConfig):
    """Shared presentation helpers (template tags, icon set). No business logic."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.core"
    label = "core"
    verbose_name = "Core UI"

    def ready(self):
        from .roles import ensure_fixed_users

        # Core has no migrations of its own, so listen to every app's
        # post_migrate signal; the handler is idempotent.
        post_migrate.connect(ensure_fixed_users, dispatch_uid="core.ensure_fixed_users")
