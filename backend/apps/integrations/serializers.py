from rest_framework import serializers

from .models import MpesaTransaction


class MpesaTransactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = MpesaTransaction
        fields = ("id", "direction", "conversation_id", "transaction_id",
                  "phone_last4", "amount", "result_code", "raw_callback",
                  "received_at", "payment_instruction", "processed_at")
        read_only_fields = fields
