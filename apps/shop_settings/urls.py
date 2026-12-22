from django.urls import path

from . import views

app_name = "settings"

urlpatterns = [
    path("", views.index, name="index"),
    # Planned routes (save settings, database backup) are listed in
    # docs/BACKEND_INTEGRATION.md and should be added here by the backend dev.
]
