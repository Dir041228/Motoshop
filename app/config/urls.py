"""Root URL configuration for the MotoShop Inventory & POS system.

Each module is mounted under its own prefix and URL namespace. Module-specific
routes (create/edit/adjust/checkout/etc.) belong in that app's own urls.py.
"""

from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from apps.core.views import health

urlpatterns = [
    # Local readiness probe for launcher.py (not linked from the user interface).
    path("health/", health, name="health"),
    path("admin/", admin.site.urls),
    path(
        "login/",
        auth_views.LoginView.as_view(
            template_name="pages/login.html", redirect_authenticated_user=True
        ),
        name="login",
    ),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("", include("apps.dashboard.urls", namespace="dashboard")),
    path("inventory/", include("apps.inventory.urls", namespace="inventory")),
    path("cashier/", include("apps.cashier.urls", namespace="cashier")),
    path("sales/", include("apps.sales.urls", namespace="sales")),
    path("reports/", include("apps.reports.urls", namespace="reports")),
    # /settings/ is owned by the shop_settings app because "settings" would
    # clash with django.conf.settings and confuse imports.
    path("settings/", include("apps.shop_settings.urls", namespace="settings")),
    path("users/", include("apps.user_management.urls", namespace="users")),
]
