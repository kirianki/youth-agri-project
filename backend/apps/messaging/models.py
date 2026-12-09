from django.db import models
from apps.core.models import BaseModel
class MessageTemplate(BaseModel):
    key = models.CharField(max_length=100, unique=True)
    channel = models.CharField(max_length=20, choices=[("sms","SMS"),("ussd","USSD"),("email","Email")])
    body_en = models.TextField(); body_sw = models.TextField(blank=True); variables = models.JSONField(default=list)
class Notification(BaseModel):
    template = models.ForeignKey(MessageTemplate, null=True, blank=True, on_delete=models.SET_NULL)
    recipient_type = models.CharField(max_length=50, blank=True); recipient_id = models.CharField(max_length=64, blank=True)
    phone_last4 = models.CharField(max_length=4, blank=True)
    channel = models.CharField(max_length=20, choices=[("sms","SMS"),("ussd","USSD"),("email","Email"),("in_app","In-app")])
    body = models.TextField()
    status = models.CharField(max_length=20, choices=[("queued","Queued"),("sent","Sent"),("delivered","Delivered"),("failed","Failed")], default="queued", db_index=True)
    provider_ref = models.CharField(max_length=100, blank=True); sent_at = models.DateTimeField(null=True, blank=True)
    related_type = models.CharField(max_length=100, blank=True); related_id = models.CharField(max_length=64, blank=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["template", "recipient_type", "recipient_id", "related_type", "related_id"], name="uq_notification_dedupe")]
