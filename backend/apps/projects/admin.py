from django.contrib import admin
from .models import WorkplanItem, Milestone, Task, CalendarEvent, Risk, Meeting
for m in (WorkplanItem, Milestone, Task, CalendarEvent, Risk, Meeting): admin.site.register(m)
