from django.contrib import admin
from .models import Account, Fund, AccountingPeriod, JournalEntry, JournalLine, Budget
for m in (Account, Fund, AccountingPeriod, JournalEntry, JournalLine, Budget): admin.site.register(m)
