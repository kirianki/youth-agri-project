from django.contrib import admin
from .models import InputItem, Store, PurchaseOrder, StockBalance, StockMovement, InputDistribution
for m in (InputItem, Store, PurchaseOrder, StockBalance, StockMovement, InputDistribution): admin.site.register(m)
