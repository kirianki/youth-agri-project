from rest_framework import serializers
from .models import (InputItem, Store, PurchaseRequest, PurchaseRequestLine,
                     PurchaseOrder, PurchaseOrderLine, GoodsReceipt, GoodsReceiptLine,
                     InputDistribution, InputDistributionLine)
class InputItemSerializer(serializers.ModelSerializer):
    class Meta: model = InputItem; fields = "__all__"
class StoreSerializer(serializers.ModelSerializer):
    class Meta: model = Store; fields = "__all__"
class PurchaseRequestSerializer(serializers.ModelSerializer):
    class Meta: model = PurchaseRequest; fields = "__all__"
class PurchaseRequestLineSerializer(serializers.ModelSerializer):
    class Meta: model = PurchaseRequestLine; fields = "__all__"
class PurchaseOrderSerializer(serializers.ModelSerializer):
    class Meta: model = PurchaseOrder; fields = "__all__"
class PurchaseOrderLineSerializer(serializers.ModelSerializer):
    class Meta: model = PurchaseOrderLine; fields = "__all__"
class GoodsReceiptSerializer(serializers.ModelSerializer):
    class Meta: model = GoodsReceipt; fields = "__all__"
class GoodsReceiptLineSerializer(serializers.ModelSerializer):
    class Meta: model = GoodsReceiptLine; fields = "__all__"
class InputDistributionSerializer(serializers.ModelSerializer):
    class Meta: model = InputDistribution; fields = "__all__"
class InputDistributionLineSerializer(serializers.ModelSerializer):
    class Meta: model = InputDistributionLine; fields = "__all__"
