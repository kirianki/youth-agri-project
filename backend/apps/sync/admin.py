from django.contrib import admin
from .models import SyncBatch, IdempotencyKey
for m in (SyncBatch, IdempotencyKey): admin.site.register(m)
