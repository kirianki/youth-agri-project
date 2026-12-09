from django.contrib import admin
from .models import Project, Region, Site
for m in (Project, Region, Site):
    admin.site.register(m)
