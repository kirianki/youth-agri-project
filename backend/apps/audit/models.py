import uuid
from django.conf import settings
from django.db import models
class AuditLog(models.Model):
    """Append-only (20): no update/delete permission for any role, incl. superuser (enforced in admin + DB grants in prod)."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor_type = models.CharField(max_length=20, choices=[("staff","Staff"),("youth_credential","Youth credential"),("system","System")])
    actor_id = models.CharField(max_length=64)
    action = models.CharField(max_length=100, db_index=True)
    entity_type = models.CharField(max_length=100, db_index=True); entity_id = models.CharField(max_length=64)
    before = models.JSONField(null=True, blank=True); after = models.JSONField(null=True, blank=True)
    reason = models.TextField(blank=True); ip = models.GenericIPAddressField(null=True, blank=True)
    device = models.ForeignKey("accounts.Device", null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    class Meta:
        app_label = "audit"
        indexes = [models.Index(fields=["entity_type", "entity_id", "created_at"])]
    def save(self, *args, **kwargs):
        if self.pk and AuditLog.objects.filter(pk=self.pk).exists():
            raise ValueError("AuditLog is append-only")
        super().save(*args, **kwargs)
class Document(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=200); category = models.CharField(max_length=100, blank=True)
    file = models.CharField(max_length=500, blank=True)  # object-storage key
    version_no = models.PositiveIntegerField(default=1)
    supersedes = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL)
    region = models.ForeignKey("geography.Region", null=True, blank=True, on_delete=models.PROTECT)
    related_type = models.CharField(max_length=100, blank=True); related_id = models.CharField(max_length=64, blank=True)
    access_scope = models.CharField(max_length=20, choices=[("project","Project"),("finance","Finance"),("restricted","Restricted")], default="project")
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    retention_until = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta: app_label = "audit"
