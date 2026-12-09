"""Audit log: append-only in code and in the admin."""
import pytest
from django.contrib import admin
from django.contrib.admin.sites import AdminSite

from apps.audit.admin import AuditLogAdmin
from apps.audit.models import AuditLog
from apps.audit.services import log_audit


@pytest.mark.django_db
def test_log_audit_creates_row_with_before_and_after():
    entry = log_audit(
        actor_type="staff", actor_id="staff-1", action="youth.registered",
        entity_type="Youth", entity_id="YTH-000001",
        before={"status": None}, after={"status": "registered"}, reason="intake",
    )
    assert entry.pk is not None
    assert entry.action == "youth.registered"
    assert entry.before == {"status": None}
    assert entry.after == {"status": "registered"}
    assert AuditLog.objects.filter(entity_type="Youth", entity_id="YTH-000001").count() == 1


@pytest.mark.django_db
def test_log_audit_allows_many_rows_for_same_entity():
    for i in range(2):
        log_audit(actor_type="system", actor_id="system", action="sync.applied",
                  entity_type="Submission", entity_id="sub-1")
    assert AuditLog.objects.filter(entity_id="sub-1").count() == 2


@pytest.mark.django_db
def test_audit_log_re_save_raises_value_error():
    entry = log_audit(actor_type="staff", actor_id="staff-1", action="youth.registered",
                      entity_type="Youth", entity_id="YTH-000001")
    entry.action = "youth.updated"
    with pytest.raises(ValueError, match="append-only"):
        entry.save()
    # The stored row is untouched by the failed re-save.
    assert AuditLog.objects.get(pk=entry.pk).action == "youth.registered"


@pytest.mark.django_db
def test_audit_log_admin_disallows_add_change_delete():
    model_admin = AuditLogAdmin(AuditLog, AdminSite())
    assert model_admin.has_add_permission(request=None) is False
    assert model_admin.has_change_permission(request=None) is False
    assert model_admin.has_delete_permission(request=None) is False
    # ... including for a specific existing row.
    entry = log_audit(actor_type="staff", actor_id="staff-1", action="x",
                      entity_type="Youth", entity_id="YTH-1")
    assert model_admin.has_change_permission(request=None, obj=entry) is False
    assert model_admin.has_delete_permission(request=None, obj=entry) is False
