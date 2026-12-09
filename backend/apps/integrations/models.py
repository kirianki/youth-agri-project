import uuid
from django.db import models
class MpesaTransaction(models.Model):
    """Append-only Daraja record (17): raw callback stored, processed idempotently."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    direction = models.CharField(max_length=10, choices=[("b2c","B2C"),("c2b","C2B")])
    conversation_id = models.CharField(max_length=100, blank=True)
    transaction_id = models.CharField(max_length=100, unique=True, null=True, blank=True)
    phone_last4 = models.CharField(max_length=4, blank=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    result_code = models.CharField(max_length=20, blank=True)
    raw_callback = models.JSONField(default=dict)
    received_at = models.DateTimeField(auto_now_add=True)
    payment_instruction = models.ForeignKey("harvest.PaymentInstruction", null=True, blank=True, on_delete=models.SET_NULL)
    processed_at = models.DateTimeField(null=True, blank=True)
    class Meta: app_label = "integrations"
