from django.urls import path

from . import cards, views

urlpatterns = [
    path('', views.store, name='store'),
    path("save/<int:product_id>/", views.save_product, name="save_product"),
    path('sale/', views.sale, name='sale'),
    path('product/<int:product_id>/', views.product_detail, name='product_detail'),

    path('cart/', views.view_cart, name='view_cart'),
    path('add/<int:product_id>/', views.add_to_cart, name='add_to_cart'),
    path('increase/<str:key>/', views.increase_quantity, name='increase_quantity'),
    path('decrease/<str:key>/', views.decrease_quantity, name='decrease_quantity'),
    path('remove/<str:key>/', views.remove_from_cart, name='remove_from_cart'),
    path('clear/', views.clear_cart, name='clear_cart'),

    path('checkout/', views.checkout, name='checkout'),
    path('orders/<int:order_id>/', views.order_confirmation, name='order_confirmation'),
    path('orders/<int:order_id>/cancel/', views.cancel_order, name='cancel_order'),
    path('my-orders/', views.my_orders, name='my_orders'),

    # Online payments: send the customer to the wallet, then the wallet sends them back here
    path('orders/<int:order_id>/pay/', views.pay_order, name='pay_order'),
    path('orders/<int:order_id>/paid/', views.payment_done, name='payment_done'),
    path('orders/<int:order_id>/payment-failed/', views.payment_failed, name='payment_failed'),
    path("payments/stripe/webhook/", cards.webhook, name="stripe_webhook"),
    path("payments/stripe/return/<int:order_id>/", views.stripe_return, name="stripe_return"),
    path('payments/khalti/return/', views.khalti_return, name='khalti_return'),
    path('payments/esewa/return/', views.esewa_return, name='esewa_return'),
]
