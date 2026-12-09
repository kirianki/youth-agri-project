from django.contrib import admin
from .models import MessageTemplate, Notification
for m in (MessageTemplate, Notification): admin.site.register(m)
