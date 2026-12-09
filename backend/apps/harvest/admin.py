from django.contrib import admin
from .models import HarvestLot, GradingResult, Sale, Settlement, SettlementLine, PaymentInstruction
for m in (HarvestLot, GradingResult, Sale, Settlement, SettlementLine, PaymentInstruction): admin.site.register(m)
