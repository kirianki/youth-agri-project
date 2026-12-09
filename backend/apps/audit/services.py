from .models import AuditLog
def log_audit(*, actor_type, actor_id, action, entity_type, entity_id, before=None, after=None, reason="", device=None):
    return AuditLog.objects.create(actor_type=actor_type, actor_id=str(actor_id), action=action,
        entity_type=entity_type, entity_id=str(entity_id), before=before, after=after, reason=reason, device=device)
