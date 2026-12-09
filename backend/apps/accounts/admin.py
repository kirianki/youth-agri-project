from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import StaffUser, StaffRegionScope, YouthCredential, Device
@admin.register(StaffUser)
class StaffUserAdmin(UserAdmin):
    list_display = ("email", "username", "job_title", "is_active", "employment_end_date")
    list_filter = ("is_active", "is_staff")
    search_fields = ("email", "username", "staff_number")
@admin.register(StaffRegionScope)
class ScopeAdmin(admin.ModelAdmin):
    list_display = ("staff", "region", "scope_level")
@admin.register(YouthCredential)
class CredentialAdmin(admin.ModelAdmin):
    list_display = ("username", "owner_type", "status", "last_used_at")
    list_filter = ("owner_type", "status")
@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ("device_uuid", "platform", "app_version", "is_revoked", "last_seen_at")
