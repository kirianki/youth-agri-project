"""Settlement algorithm (38): Decimal, snapshot wins, rounding residual
to the largest share, shares sum to net. No payment without approval."""
from decimal import Decimal, ROUND_HALF_UP
from django.db import transaction
from django.utils import timezone
from apps.core.services import next_code
from .models import Settlement, SettlementLine

def _round2(v):
    return Decimal(v).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

def compute_settlement(*, lot, price_per_kg, deductions, members, computed_by=None):
    """deductions: [(label, Decimal amount)] in configured order.
    members: list of Youth objects sharing the net equally (default split, 46).
    Returns the computed Settlement (status=computed)."""
    if lot.settlements.filter(status__in=["draft", "computed", "approved", "paid"]).exists():
        raise ValueError("An active settlement already exists for this lot")
    net_weight = lot.grading.net_weight_kg if hasattr(lot, "grading") else lot.gross_weight_kg
    gross = _round2(net_weight * Decimal(str(price_per_kg)))
    total_deductions = sum((Decimal(str(a)) for _, a in deductions), Decimal("0"))
    net = gross - total_deductions
    if net < 0:
        raise ValueError("Deductions exceed gross — flagged for review, not auto-paid")
    with transaction.atomic():
        settlement = Settlement.objects.create(code=next_code("STL"), lot=lot, region=lot.region,
            status="computed", gross_amount=gross, total_deductions=total_deductions,
            net_payable=net, computed_at=timezone.now(), created_by=computed_by)
        SettlementLine.objects.create(settlement=settlement, line_type="gross", description="Gross harvest value", amount=gross)
        for label, amount in deductions:
            SettlementLine.objects.create(settlement=settlement, line_type="other_deduction", description=label, amount=-Decimal(str(amount)))
        if members:
            share = (net / len(members)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            shares = [share] * len(members)
            residual = net - sum(shares, Decimal("0"))
            if shares:
                shares[0] += residual  # largest-share rule: residual to first (largest) share
                if residual:
                    SettlementLine.objects.create(settlement=settlement, line_type="rounding", description="Rounding residual", amount=residual)
            for youth, amount in zip(members, shares):
                SettlementLine.objects.create(settlement=settlement, line_type="youth_share", description=f"Share for {youth.code}", amount=amount, youth=youth, group=lot.group)
        if members:
            assert sum((l.amount for l in settlement.lines.filter(line_type="youth_share")), Decimal("0")) == net
    return settlement


# Guarded transition maps (used by the generic transition action).
HARVEST_LOT_TRANSITIONS = {
    "collected": {"graded", "rejected"},
    "graded": {"aggregated", "sold", "settled", "rejected"},
    "aggregated": {"sold", "settled"},
    "sold": {"settled"},
    "settled": set(),
    "rejected": set(),
}
AGGREGATION_TRANSITIONS = {
    "open": {"sold", "closed"},
    "sold": set(),
    "closed": set(),
}
SALE_TRANSITIONS = {
    "draft": {"confirmed", "cancelled"},
    "confirmed": {"paid", "cancelled"},
    "paid": set(),
    "cancelled": set(),
}
SETTLEMENT_TRANSITIONS = {
    "draft": {"computed", "reversed"},
    "computed": {"approved", "reversed"},
    "approved": {"paid", "reversed"},
    "paid": {"reversed"},
    "reversed": set(),
}
PAYMENT_TRANSITIONS = {
    "draft": {"approved", "cancelled"},
    "approved": {"sent", "cancelled", "failed"},
    "sent": {"confirmed", "failed", "reversed"},
    "confirmed": {"reversed"},
    "failed": {"approved", "cancelled"},
    "reversed": set(),
    "cancelled": set(),
}
PAYMENT_BATCH_TRANSITIONS = {
    "draft": {"approved", "cancelled"},
    "approved": {"sent", "cancelled"},
    "sent": {"confirmed", "cancelled"},
    "confirmed": set(),
    "cancelled": set(),
}


def grade_lot(lot, *, grade, net_weight_kg, deduction_weight_kg, graded_by, notes=""):
    """Create the GradingResult and move the lot collected -> graded."""
    from django.db import transaction as _tx
    from apps.core.services import transition as _transition
    from .models import GradingResult

    with _tx.atomic():
        result, _ = GradingResult.objects.update_or_create(
            lot=lot, defaults={"grade": grade, "net_weight_kg": net_weight_kg,
                               "deduction_weight_kg": deduction_weight_kg,
                               "graded_by": graded_by, "notes": notes})
        if lot.status == "collected":
            _transition(lot, "graded", HARVEST_LOT_TRANSITIONS, actor=graded_by)
    return result


def sell_aggregation(aggregation, *, buyer, price_per_kg, sold_on, actor):
    """Create a Sale from an aggregation's lots; aggregation and lots -> sold."""
    from decimal import Decimal as _Decimal
    from django.db import transaction as _tx
    from django.utils import timezone as _tz
    from apps.core.services import next_code as _next_code, transition as _transition
    from .models import AggregationLot, Sale

    lots = [al.lot for al in aggregation.lots.select_related("lot")]
    total_qty = sum(
        (Decimal(str(al.lot.grading.net_weight_kg)) if hasattr(al.lot, "grading")
         else Decimal(str(al.lot.gross_weight_kg))) for al in aggregation.lots.select_related("lot")
    ) if lots else _Decimal("0")
    # Recompute cleanly from the lot list.
    total_qty = _Decimal("0")
    for lot in lots:
        total_qty += Decimal(str(lot.grading.net_weight_kg)) if hasattr(lot, "grading") else Decimal(str(lot.gross_weight_kg))
    gross = _round2(total_qty * _Decimal(str(price_per_kg)))
    with _tx.atomic():
        sale = Sale.objects.create(
            code=_next_code("SAL"), aggregation=aggregation, buyer=buyer,
            region=aggregation.region, sold_on=sold_on or _tz.now().date(),
            quantity_kg=total_qty, price_per_kg=price_per_kg, gross_amount=gross,
            status="confirmed", created_by=actor)
        if aggregation.status == "open":
            _transition(aggregation, "sold", AGGREGATION_TRANSITIONS, actor=actor)
        for lot in lots:
            if lot.status in ("graded", "aggregated"):
                _transition(lot, "sold", HARVEST_LOT_TRANSITIONS, actor=actor)
    return sale


class SettlementApprovalError(ValueError):
    pass


def approve_settlement(settlement, approver):
    """computed -> approved (maker-checker) + one PaymentInstruction per
    youth_share line. Idempotent: existing instructions are reused."""
    import uuid
    from django.db import transaction as _tx
    from apps.core.services import guarded_transition as _guarded
    from .models import PaymentInstruction

    if settlement.status != "computed":
        raise SettlementApprovalError(f"Settlement {settlement.code} is {settlement.status}, not computed")
    creator = settlement.created_by
    if creator is not None and getattr(creator, "pk", None) == getattr(approver, "pk", None):
        raise SettlementApprovalError("Maker-checker: the user who computed a settlement cannot approve it")
    with _tx.atomic():
        _guarded(settlement, "approved", SETTLEMENT_TRANSITIONS, actor=approver)
        instructions = []
        for line in settlement.lines.filter(line_type="youth_share"):
            instruction, _ = PaymentInstruction.objects.get_or_create(
                settlement_line=line,
                status__in=["draft", "approved", "sent"],
                defaults={
                    "code": next_code("PAY"), "payee_type": "youth", "youth": line.youth,
                    "group": line.group, "region": settlement.region,
                    "amount": line.amount, "method": "mpesa_b2c",
                    "status": "draft",
                    "idempotency_key": str(uuid.uuid4()),
                    "created_by": approver,
                })
            instructions.append(instruction)
    return instructions


def create_payment_batch(instructions, *, region, created_by):
    """Create a PaymentBatch and link the given instructions to it."""
    from django.db import transaction as _tx
    from .models import PaymentBatch

    total = sum((Decimal(str(i.amount)) for i in instructions), Decimal("0"))
    with _tx.atomic():
        batch = PaymentBatch.objects.create(
            code=next_code("PBT"), region=region, status="draft",
            total_amount=total, created_by=created_by)
        for instruction in instructions:
            instruction.batch = batch
            instruction.save(update_fields=["batch", "updated_at", "version"])
    return batch


def send_payment_instruction(instruction, actor):
    """approved -> sent; enqueues the M-Pesa send (degrades to queued if
    Celery/the Daraja task is unavailable)."""
    from django.utils import timezone as _tz
    from apps.core.services import guarded_transition as _guarded

    _guarded(instruction, "sent", PAYMENT_TRANSITIONS, actor=actor)
    instruction.sent_at = _tz.now()
    instruction.save(update_fields=["sent_at", "updated_at", "version"])
    try:
        from celery import current_app
        current_app.send_task(
            "apps.integrations.tasks.send_mpesa_payment",
            kwargs={"payment_instruction_id": str(instruction.id)},
        )
    except Exception:
        # Celery/broker down: the instruction stays "sent" (queued for
        # retry by the payment_retry task); the send is not lost.
        pass
    return instruction


def reverse_payment_instruction(instruction, actor, reason=""):
    """Create a reversal instruction; the original is never edited except
    for its status (sent/confirmed/approved -> reversed)."""
    import uuid
    from django.db import transaction as _tx
    from apps.core.services import guarded_transition as _guarded
    from .models import PaymentInstruction

    if instruction.status not in ("sent", "confirmed", "approved"):
        raise ValueError(f"Cannot reverse a {instruction.status} payment instruction")
    with _tx.atomic():
        reversal = PaymentInstruction.objects.create(
            code=next_code("PAY"), payee_type=instruction.payee_type,
            youth=instruction.youth, group=instruction.group, party=instruction.party,
            region=instruction.region, amount=-instruction.amount,
            method=instruction.method, status="draft",
            settlement_line=None, batch=None,
            failure_reason=reason or f"Reversal of {instruction.code}",
            idempotency_key=str(uuid.uuid4()), created_by=actor)
        _guarded(instruction, "reversed", PAYMENT_TRANSITIONS, actor=actor)
    return reversal
