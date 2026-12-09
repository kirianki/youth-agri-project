from django.contrib import admin
from .models import ConfigSetting, ConfigVersion, RuleSnapshot, ApprovalRequest
for m in (ConfigSetting, ConfigVersion, RuleSnapshot, ApprovalRequest):
    admin.site.register(m)
