from django.urls import path

from . import views

app_name = "cashier"

urlpatterns = [
    path("", views.index, name="index"),
    path("cart/add/", views.cart_add, name="cart_add"),
    path("cart/update/", views.cart_update, name="cart_update"),
    path("cart/remove/", views.cart_remove, name="cart_remove"),
    path("cart/clear/", views.cart_clear, name="cart_clear"),
    path("checkout/", views.checkout_view, name="checkout"),
]
