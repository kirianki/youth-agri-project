import uuid
from decimal import Decimal

from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.exceptions import error_payload
from apps.core.services import next_code
from apps.core.views import ScopedModelViewSet
from apps.config_rules.services import resolve as config_resolve, snapshot as config_snapshot
from .models import (HarvestLot, GradingResult, Aggregation, Sale, Settlement,
                     PaymentBatch, PaymentInstruction)
from .serializers import (HarvestLotSerializer, GradingResultSerializer, AggregationSerializer,
                          SaleSerializer, SettlementSerializer, PaymentBatchSerializer,
                          PaymentInstructionSerializer)
from .services import (HARVEST_LOT_TRANSITIONS, AGGREGATION_TRANSITIONS, SALE_TRANSITIONS,
                       SETTLEMENT_TRANSITIONS, PAYMENT_TRANSITIONS, PAYMENT_BATCH_TRANSITIONS,
                       approve_settlement, compute_settlement, create_payment_batch,
                       grade_lot, reverse_payment_instruction, sell_aggregation,
                       send_payment_instruction, SettlementApprovalError)


class HarvestLotViewSet(ScopedModelViewSet):
    queryset = HarvestLot.objects.filter(is_deleted=False); serializer_class = HarvestLotSerializer
    search_fields = ["code"]
    ALLOWED_TRANSITIONS = HARVEST_LOT_TRANSITIONS

    @action(detail=True, methods=["post"])
    def grade(self, request, pk=None):
        obj = self.get_object()
        data = request.data or {}
        try:
            grade = data["grade"]
            net = Decimal(str(data["net_weight_kg"]))
            deduction = Decimal(str(data.get("deduction_weight_kg", 0)))
        except (KeyError, TypeError, ValueError):
            return Response(error_payload("validation_error",
                                          "`grade`, `net_weight_kg` and `deduction_weight_kg` are required.",
                                          fields={"net_weight_kg": ["This field is required."]}),
                            status=status.HTTP_400_BAD_REQUEST)
        result = grade_lot(obj, grade=grade, net_weight_kg=net, deduction_weight_kg=deduction,
                           graded_by=request.user, notes=data.get("notes", ""))
        return Response(GradingResultSerializer(result).data, status=status.HTTP_201_CREATED)


class AggregationViewSet(ScopedModelViewSet):
    queryset = Aggregation.objects.filter(is_deleted=False); serializer_class = AggregationSerializer
    search_fields = ["code"]
    ALLOWED_TRANSITIONS = AGGREGATION_TRANSITIONS

    @action(detail=True, methods=["post"])
    def sell(self, request, pk=None):
        obj = self.get_object()
        data = request.data or {}
        from apps.people.models import RegisterParty
        try:
            buyer = RegisterParty.objects.get(pk=data["buyer_id"])
            price = Decimal(str(data["price_per_kg"]))
        except (KeyError, TypeError, ValueError, RegisterParty.DoesNotExist):
            return Response(error_payload("validation_error",
                                          "`buyer_id` and `price_per_kg` are required and must be valid."),
                            status=status.HTTP_400_BAD_REQUEST)
        sale = sell_aggregation(obj, buyer=buyer, price_per_kg=price,
                                sold_on=data.get("sold_on"), actor=request.user)
        return Response(SaleSerializer(sale).data, status=status.HTTP_201_CREATED)


class SaleViewSet(ScopedModelViewSet):
    queryset = Sale.objects.filter(is_deleted=False); serializer_class = SaleSerializer
    search_fields = ["code", "invoice_ref"]
    ALLOWED_TRANSITIONS = SALE_TRANSITIONS


class SettlementViewSet(ScopedModelViewSet):
    queryset = Settlement.objects.filter(is_deleted=False); serializer_class = SettlementSerializer
    search_fields = ["code"]
    ALLOWED_TRANSITIONS = SETTLEMENT_TRANSITIONS

    @action(detail=False, methods=["post"], url_path="compute")
    def compute(self, request):
        data = request.data or {}
        try:
            lot = HarvestLot.objects.get(pk=data["lot_id"])
        except (KeyError, TypeError, ValueError, HarvestLot.DoesNotExist):
            return Response(error_payload("validation_error", "`lot_id` is required and must be valid."),
                            status=status.HTTP_400_BAD_REQUEST)
        # Resolve price/deductions from config when not supplied, and
        # snapshot the resolved rules onto the settlement.
        resolved = {}
        price = data.get("price_per_kg")
        if price is None:
            value, prov = config_resolve("harvest.price_per_kg", region=lot.region, season_crop=lot.season_crop)
            resolved["harvest.price_per_kg"] = {"value": value, "provenance": prov}
            price = value
        deductions_in = data.get("deductions")
        deductions = []
        if deductions_in is None:
            value, prov = config_resolve("harvest.deductions", region=lot.region, season_crop=lot.season_crop)
            resolved["harvest.deductions"] = {"value": value, "provenance": prov}
            if isinstance(value, list):
                deductions = [(str(d.get("label", "deduction")), Decimal(str(d.get("amount", 0)))) for d in value]
            elif isinstance(value, dict):
                deductions = [(k, Decimal(str(v))) for k, v in value.items()]
        elif isinstance(deductions_in, list):
            for d in deductions_in:
                if isinstance(d, dict):
                    deductions.append((str(d.get("label", "deduction")), Decimal(str(d.get("amount", 0)))))
                else:
                    deductions.append(("deduction", Decimal(str(d))))
        elif isinstance(deductions_in, dict):
            deductions = [(k, Decimal(str(v))) for k, v in deductions_in.items()]
        if price is None:
            return Response(error_payload("validation_error",
                                          "`price_per_kg` is required (no configured harvest.price_per_kg).",
                                          fields={"price_per_kg": ["This field is required."]}),
                            status=status.HTTP_400_BAD_REQUEST)
        if lot.group is not None:
            members = [m.youth for m in lot.group.memberships.filter(left_on__isnull=True)]
        elif lot.youth is not None:
            members = [lot.youth]
        else:
            members = []
        try:
            settlement = compute_settlement(lot=lot, price_per_kg=Decimal(str(price)),
                                            deductions=deductions, members=members,
                                            computed_by=request.user)
        except ValueError as exc:
            return Response(error_payload("invalid_transition", str(exc)), status=status.HTTP_409_CONFLICT)
        if resolved:
            snap = config_snapshot("settlement", str(settlement.id), resolved)
            settlement.rule_snapshot = snap
            settlement.save(update_fields=["rule_snapshot", "updated_at", "version"])
        return Response(self.get_serializer(settlement).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        obj = self.get_object()
        try:
            instructions = approve_settlement(obj, request.user)
        except SettlementApprovalError as exc:
            return Response(error_payload("maker_checker", str(exc)), status=status.HTTP_403_FORBIDDEN)
        except ValueError as exc:
            return Response(error_payload("invalid_transition", str(exc)), status=status.HTTP_409_CONFLICT)
        obj.refresh_from_db()
        return Response({"settlement": self.get_serializer(obj).data,
                         "payment_instructions": PaymentInstructionSerializer(instructions, many=True).data})


class PaymentBatchViewSet(ScopedModelViewSet):
    queryset = PaymentBatch.objects.filter(is_deleted=False); serializer_class = PaymentBatchSerializer
    search_fields = ["code"]
    ALLOWED_TRANSITIONS = PAYMENT_BATCH_TRANSITIONS


class PaymentInstructionViewSet(ScopedModelViewSet):
    queryset = PaymentInstruction.objects.filter(is_deleted=False); serializer_class = PaymentInstructionSerializer
    search_fields = ["code"]
    ALLOWED_TRANSITIONS = PAYMENT_TRANSITIONS

    def perform_create(self, serializer):
        serializer.save(code=next_code("PAY"), idempotency_key=str(uuid.uuid4()),
                        created_by=self.request.user)

    @action(detail=False, methods=["post"], url_path="batch")
    def create_batch(self, request):
        data = request.data or {}
        ids = data.get("instruction_ids") or []
        instructions = list(PaymentInstruction.objects.filter(pk__in=ids))
        if not instructions or len(instructions) != len(ids):
            return Response(error_payload("validation_error", "`instruction_ids` must list existing instructions."),
                            status=status.HTTP_400_BAD_REQUEST)
        region = instructions[0].region
        if any(i.region_id != region.id for i in instructions):
            return Response(error_payload("validation_error", "All instructions in a batch must share a region."),
                            status=status.HTTP_400_BAD_REQUEST)
        batch = create_payment_batch(instructions, region=region, created_by=request.user)
        return Response(PaymentBatchSerializer(batch).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        from apps.core.services import guarded_transition
        obj = self.get_object()
        try:
            guarded_transition(obj, "approved", PAYMENT_TRANSITIONS, actor=request.user)
        except Exception as exc:
            from apps.core.services import InvalidTransition, MakerCheckerError
            if isinstance(exc, MakerCheckerError):
                return Response(error_payload("maker_checker", str(exc)), status=status.HTTP_403_FORBIDDEN)
            return Response(error_payload("invalid_transition", str(exc)), status=status.HTTP_409_CONFLICT)
        obj.refresh_from_db()
        return Response(self.get_serializer(obj).data)

    @action(detail=True, methods=["post"])
    def send(self, request, pk=None):
        obj = self.get_object()
        try:
            send_payment_instruction(obj, request.user)
        except Exception as exc:
            from apps.core.services import InvalidTransition, MakerCheckerError
            if isinstance(exc, MakerCheckerError):
                return Response(error_payload("maker_checker", str(exc)), status=status.HTTP_403_FORBIDDEN)
            return Response(error_payload("invalid_transition", str(exc)), status=status.HTTP_409_CONFLICT)
        obj.refresh_from_db()
        return Response(self.get_serializer(obj).data)

    @action(detail=True, methods=["post"])
    def reverse(self, request, pk=None):
        obj = self.get_object()
        try:
            reversal = reverse_payment_instruction(obj, request.user, reason=(request.data or {}).get("reason", ""))
        except ValueError as exc:
            return Response(error_payload("invalid_transition", str(exc)), status=status.HTTP_409_CONFLICT)
        return Response(self.get_serializer(reversal).data, status=status.HTTP_201_CREATED)
