from django.urls import path

from . import views

app_name = "sales"

urlpatterns = [
    path("", views.index, name="index"),
    path("export/", views.export, name="export"),
    path("<int:pk>/receipt/", views.receipt, name="receipt"),
]
