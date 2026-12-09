from django.contrib import admin
from .models import FormDefinition, FormVersion, FormAssignment, ReportingObligation, Submission
for m in (FormDefinition, FormVersion, FormAssignment, ReportingObligation, Submission): admin.site.register(m)
