from django.urls import path

from . import views

app_name = "sales"

urlpatterns = [
    path("", views.index, name="index"),
    # Planned routes (transaction detail / receipt) are listed in
    # docs/BACKEND_INTEGRATION.md and should be added here by the backend dev.
]
