from rest_framework import serializers
from .models import (HarvestLot, GradingResult, Aggregation, AggregationLot, Sale,
                     Settlement, SettlementLine, PaymentBatch, PaymentInstruction)
class HarvestLotSerializer(serializers.ModelSerializer):
    class Meta: model = HarvestLot; fields = "__all__"
class GradingResultSerializer(serializers.ModelSerializer):
    class Meta: model = GradingResult; fields = "__all__"
class AggregationSerializer(serializers.ModelSerializer):
    class Meta: model = Aggregation; fields = "__all__"
class AggregationLotSerializer(serializers.ModelSerializer):
    class Meta: model = AggregationLot; fields = "__all__"
class SaleSerializer(serializers.ModelSerializer):
    class Meta: model = Sale; fields = "__all__"
class SettlementSerializer(serializers.ModelSerializer):
    class Meta: model = Settlement; fields = "__all__"
class SettlementLineSerializer(serializers.ModelSerializer):
    class Meta: model = SettlementLine; fields = "__all__"
class PaymentBatchSerializer(serializers.ModelSerializer):
    class Meta: model = PaymentBatch; fields = "__all__"
class PaymentInstructionSerializer(serializers.ModelSerializer):
    class Meta: model = PaymentInstruction; fields = "__all__"
    read_only_fields = ("code", "idempotency_key")
