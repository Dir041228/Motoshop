from django.urls import path

from . import views

app_name = "users"

urlpatterns = [
    path("", views.index, name="index"),
    path("cashiers/create/", views.create, name="create"),
    path("cashiers/<int:pk>/edit/", views.edit, name="edit"),
    path("cashiers/<int:pk>/delete/", views.delete, name="delete"),
]
