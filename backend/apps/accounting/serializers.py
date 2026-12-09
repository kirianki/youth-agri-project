from rest_framework import serializers
from .models import (Account, JournalEntry, JournalLine, Budget, BudgetLine,
                     Fund, AccountingPeriod, BankAccount, StatementLine)
class AccountSerializer(serializers.ModelSerializer):
    class Meta: model = Account; fields = "__all__"
class JournalEntrySerializer(serializers.ModelSerializer):
    class Meta: model = JournalEntry; fields = "__all__"
class JournalLineSerializer(serializers.ModelSerializer):
    class Meta: model = JournalLine; fields = "__all__"
class BudgetSerializer(serializers.ModelSerializer):
    class Meta: model = Budget; fields = "__all__"
class BudgetLineSerializer(serializers.ModelSerializer):
    class Meta: model = BudgetLine; fields = "__all__"
class FundSerializer(serializers.ModelSerializer):
    class Meta: model = Fund; fields = "__all__"
class AccountingPeriodSerializer(serializers.ModelSerializer):
    class Meta: model = AccountingPeriod; fields = "__all__"
class BankAccountSerializer(serializers.ModelSerializer):
    class Meta: model = BankAccount; fields = "__all__"
class StatementLineSerializer(serializers.ModelSerializer):
    class Meta: model = StatementLine; fields = "__all__"
