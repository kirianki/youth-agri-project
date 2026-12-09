from decimal import Decimal

from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.exceptions import error_payload
from apps.core.views import ScopedModelViewSet
from .models import (Account, JournalEntry, Budget, Fund, AccountingPeriod,
                     BudgetLine, BankAccount, StatementLine)
from .serializers import (AccountSerializer, JournalEntrySerializer, BudgetSerializer,
                          FundSerializer, AccountingPeriodSerializer, BudgetLineSerializer,
                          BankAccountSerializer, StatementLineSerializer)
from .services import ClosedPeriod, UnbalancedJournal, create_journal_entry

BUDGET_TRANSITIONS = {
    "draft": {"approved"},
    "approved": {"revised", "closed"},
    "revised": {"approved", "closed"},
    "closed": set(),
}
PERIOD_TRANSITIONS = {
    "open": {"closing", "closed"},
    "closing": {"closed", "open"},
    "closed": set(),
}


class AccountViewSet(ScopedModelViewSet):
    queryset = Account.objects.filter(is_deleted=False); serializer_class = AccountSerializer
    search_fields = ["name", "code"]
    # Accounts are global reference data (no region path).
    scope_region_field = ""


class FundViewSet(ScopedModelViewSet):
    queryset = Fund.objects.filter(is_deleted=False); serializer_class = FundSerializer
    search_fields = ["name", "code"]
    scope_region_field = ""


class AccountingPeriodViewSet(ScopedModelViewSet):
    queryset = AccountingPeriod.objects.filter(is_deleted=False); serializer_class = AccountingPeriodSerializer
    ALLOWED_TRANSITIONS = PERIOD_TRANSITIONS
    scope_region_field = ""

    @action(detail=True, methods=["post"])
    def close(self, request, pk=None):
        obj = self.get_object()
        if obj.status == "closed":
            return Response(error_payload("invalid_transition", "Period is already closed."),
                            status=status.HTTP_409_CONFLICT)
        if obj.status not in ("open", "closing"):
            return Response(error_payload("invalid_transition", f"Period is {obj.status}."),
                            status=status.HTTP_409_CONFLICT)
        if JournalEntry.objects.filter(period=obj, status="draft").exists():
            return Response(error_payload("invalid_transition",
                                          "Cannot close a period with draft journal entries."),
                            status=status.HTTP_409_CONFLICT)
        obj.status = "closed"
        obj.closed_by = request.user
        obj.closed_at = timezone.now()
        obj.save(update_fields=["status", "closed_by", "closed_at", "updated_at", "version"])
        return Response(self.get_serializer(obj).data)


class JournalEntryViewSet(ScopedModelViewSet):
    queryset = JournalEntry.objects.all(); serializer_class = JournalEntrySerializer
    search_fields = ["code", "description"]
    # Journals reach a region through their lines; keep them visible to
    # staff (period-scoped by the period check on post, not by region).

    @action(detail=True, methods=["post"])
    def post(self, request, pk=None):
        obj = self.get_object()
        if obj.status != "draft":
            return Response(error_payload("invalid_transition", f"Journal is {obj.status}, not draft."),
                            status=status.HTTP_409_CONFLICT)
        if obj.period.status == "closed":
            return Response(error_payload("closed_period", "Cannot post to a closed period."),
                            status=status.HTTP_409_CONFLICT)
        lines = list(obj.lines.all())
        if not lines:
            return Response(error_payload("validation_error", "Journal has no lines."),
                            status=status.HTTP_400_BAD_REQUEST)
        total_debit = sum((Decimal(str(l.debit)) for l in lines), Decimal("0"))
        total_credit = sum((Decimal(str(l.credit)) for l in lines), Decimal("0"))
        if total_debit != total_credit or total_debit == 0:
            return Response(error_payload("unbalanced_journal",
                                          f"Journal must balance: debit {total_debit} != credit {total_credit}."),
                            status=status.HTTP_409_CONFLICT)
        obj.status = "posted"
        obj.total_debit = total_debit
        obj.total_credit = total_credit
        obj.posted_by = request.user
        obj.posted_at = timezone.now()
        obj.save(update_fields=["status", "total_debit", "total_credit", "posted_by", "posted_at"])
        return Response(self.get_serializer(obj).data)

    @action(detail=True, methods=["post"])
    def reverse(self, request, pk=None):
        obj = self.get_object()
        if obj.status != "posted":
            return Response(error_payload("invalid_transition", f"Only a posted journal can be reversed (is {obj.status})."),
                            status=status.HTTP_409_CONFLICT)
        lines = list(obj.lines.all())
        reversed_lines = []
        for line in lines:
            dims = {"region": line.region, "season": line.season, "activity": line.activity,
                    "fund": line.fund, "party": line.party, "youth": line.youth,
                    "group": line.group, "memo": f"Reversal of {obj.code}"}
            reversed_lines.append((line.account, line.credit, line.debit, dims))
        try:
            reversal = create_journal_entry(
                period=obj.period, entry_date=timezone.now().date(),
                description=f"Reversal of {obj.code}",
                lines=reversed_lines, source_type="JournalEntry", source_id=str(obj.id),
                posted_by=request.user)
        except (UnbalancedJournal, ClosedPeriod) as exc:
            return Response(error_payload("invalid_transition", str(exc)), status=status.HTTP_409_CONFLICT)
        reversal.reversal_of = obj
        reversal.save(update_fields=["reversal_of"])
        obj.status = "reversed"
        obj.save(update_fields=["status"])
        return Response(self.get_serializer(reversal).data, status=status.HTTP_201_CREATED)


class BudgetViewSet(ScopedModelViewSet):
    queryset = Budget.objects.filter(is_deleted=False); serializer_class = BudgetSerializer
    search_fields = ["name"]
    ALLOWED_TRANSITIONS = BUDGET_TRANSITIONS
    scope_region_field = ""


class BudgetLineViewSet(ScopedModelViewSet):
    queryset = BudgetLine.objects.filter(is_deleted=False); serializer_class = BudgetLineSerializer


class BankAccountViewSet(ScopedModelViewSet):
    queryset = BankAccount.objects.filter(is_deleted=False); serializer_class = BankAccountSerializer
    search_fields = ["name"]
    scope_region_field = ""


class StatementLineViewSet(ScopedModelViewSet):
    queryset = StatementLine.objects.filter(is_deleted=False); serializer_class = StatementLineSerializer
    search_fields = ["reference", "narrative"]
    # Statement lines reach no region directly (bank account is global);
    # visible to authenticated staff.
    scope_region_field = ""
