from django.urls import path

from . import views

urlpatterns = [
    # Daraja webhooks (AllowAny + optional shared-secret header).
    path("mpesa/b2c-result/", views.mpesa_b2c_result, name="mpesa-b2c-result"),
    path("mpesa/timeout/", views.mpesa_timeout, name="mpesa-timeout"),
    # SMS delivery receipts.
    path("sms/delivery/", views.sms_delivery, name="sms-delivery"),
    # Minimal USSD gateway endpoint.
    path("ussd/", views.ussd, name="ussd"),
    # Staff read-only M-Pesa ledger (authenticated; region-scoped).
    path("mpesa/transactions/", views.mpesa_transaction_list, name="mpesa-transactions"),
    path("mpesa/transactions/<uuid:pk>/", views.mpesa_transaction_detail,
         name="mpesa-transaction-detail"),
]
