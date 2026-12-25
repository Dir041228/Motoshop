from django.urls import path

from . import views

app_name = "sales"

urlpatterns = [
    path("", views.index, name="index"),
    path("refunds/", views.refunds, name="refunds"),
    path("export/", views.export, name="export"),
    path("export/pdf/", views.pdf_download, name="pdf"),
    path("<int:pk>/refund/", views.refund, name="refund"),
    path("<int:pk>/receipt/", views.receipt, name="receipt"),
]
