from django.urls import path

from . import views

app_name = "settings"

urlpatterns = [
    path("", views.index, name="index"),
    path("save/", views.save, name="save"),
    path("backup/", views.backup, name="backup"),
]
