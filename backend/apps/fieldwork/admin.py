from django.contrib import admin
from .models import FieldVisit, Issue, Intervention
for m in (FieldVisit, Issue, Intervention): admin.site.register(m)
