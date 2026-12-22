from django.urls import path

from . import views

app_name = "inventory"

urlpatterns = [
    path("", views.index, name="index"),
    # Planned routes (create / edit / delete / stock adjustment) are listed in
    # docs/BACKEND_INTEGRATION.md and should be added here by the backend dev.
]
