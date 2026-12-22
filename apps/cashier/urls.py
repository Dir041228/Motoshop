from django.urls import path

from . import views

app_name = "cashier"

urlpatterns = [
    path("", views.index, name="index"),
    # Planned routes (product search, cart actions, checkout) are listed in
    # docs/BACKEND_INTEGRATION.md and should be added here by the backend dev.
]
