from django.urls import path

from . import views

app_name = "reports"

urlpatterns = [
    path("", views.index, name="index"),
    # Planned routes (CSV export / report data) are listed in
    # docs/BACKEND_INTEGRATION.md and should be added here by the backend dev.
]
