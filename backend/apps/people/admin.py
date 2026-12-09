from django.contrib import admin
from .models import Youth, Group, GroupMembership, RegisterParty, EligibilityCheck, Consent
for m in (Youth, Group, GroupMembership, RegisterParty, EligibilityCheck, Consent):
    admin.site.register(m)
