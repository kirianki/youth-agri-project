"""AI-assisted reporting (design §41).

Golden rule: figures are computed and locked by the system FIRST. The AI
writes narrative only — never numbers. A draft fails closed: any adapter
error leaves the narrative empty and the draft in ``draft`` status, with
the error recorded in ``prompt_log``. Nothing is sent to a donor without
human sign-off (maker-checker: the preparer cannot sign off).
"""
import logging
import os
import re
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.core.services import InvalidTransition, publish_outbox
from .models import Indicator, ReportDraft

logger = logging.getLogger(__name__)

_NUMBER_RE = re.compile(r"\d[\d,]*\.?\d*")


class AiAdapterError(Exception):
    pass


class HallucinatedFigure(AiAdapterError):
    """The AI returned a number that is not in the locked figures."""


def _env(name, default=None):
    value = getattr(settings, name, None)
    if value in (None, ""):
        value = os.environ.get(name, default)
    return value if value not in (None, "") else default


def _dec(value):
    return value if isinstance(value, Decimal) else Decimal(str(value or 0))


def _by_region(qs, region_field="region"):
    """Disaggregation helper: {region_code: count} for a queryset."""
    from django.db.models import Count
    rows = (qs.values(f"{region_field}__code")
            .annotate(n=Count("pk")).order_by(f"{region_field}__code"))
    return {row[f"{region_field}__code"]: row["n"] for row in rows if row[f"{region_field}__code"]}


# -- indicator queries ----------------------------------------------------
def _q_youths_registered(region, season):
    from apps.people.models import Youth
    qs = Youth.objects.exclude(status="exited")
    if region is not None:
        qs = qs.filter(region=region)
    return {"value": qs.count(), "by_region": _by_region(qs)}


def _q_youths_trained(region, season):
    from django.db.models import Count
    from apps.training.models import Attendance
    qs = Attendance.objects.filter(present=True, youth__isnull=False,
                                   event__training_type="youth",
                                   event__status="completed")
    if region is not None:
        qs = qs.filter(event__region=region)
    value = qs.values("youth_id").distinct().count()
    by_region = {}
    for row in qs.values("event__region__code").annotate(
            n=Count("youth_id", distinct=True)):
        if row["event__region__code"]:
            by_region[row["event__region__code"]] = row["n"]
    return {"value": value, "by_region": by_region}


def _q_groups_active(region, season):
    from apps.people.models import Group
    qs = Group.objects.filter(status="active")
    if region is not None:
        qs = qs.filter(region=region)
    return {"value": qs.count(), "by_region": _by_region(qs)}


def _q_reports_submitted(region, season):
    from apps.forms.models import Submission
    qs = Submission.objects.filter(status__in=("received", "accepted", "queried"))
    if region is not None:
        qs = qs.filter(region=region)
    if season is not None:
        qs = qs.filter(season_crop__season=season)
    return {"value": qs.count(), "by_region": _by_region(qs)}


def _q_reports_on_time_pct(region, season):
    from apps.forms.models import ReportingObligation
    qs = ReportingObligation.objects.filter(submission__isnull=False)
    if region is not None:
        qs = qs.filter(region=region)
    if season is not None:
        qs = qs.filter(season_crop__season=season)
    total = qs.count()
    if total == 0:
        return {"value": Decimal("0"), "by_region": {}}
    on_time = 0
    by_region, by_region_total = {}, {}
    for ob in qs.select_related("submission", "region"):
        received = (ob.submission.received_at.date()
                    if ob.submission.received_at else None)
        timely = received is not None and received <= ob.due_date
        on_time += 1 if timely else 0
        code = ob.region.code if ob.region_id else "?"
        by_region_total[code] = by_region_total.get(code, 0) + 1
        if timely:
            by_region[code] = by_region.get(code, 0) + 1
    pct = (Decimal(on_time) * Decimal("100") / Decimal(total)).quantize(Decimal("0.01"))
    by_region_pct = {code: str((Decimal(n) * Decimal("100")
                                / Decimal(by_region_total[code])).quantize(Decimal("0.01")))
                     for code, n in by_region.items()}
    return {"value": pct, "by_region": by_region_pct}


def _q_harvest_kg(region, season):
    from apps.harvest.models import GradingResult
    qs = GradingResult.objects.select_related("lot__season_crop__season", "lot__region")
    if region is not None:
        qs = qs.filter(lot__region=region)
    if season is not None:
        qs = qs.filter(lot__season_crop__season=season)
    total = qs.aggregate(t=Sum("net_weight_kg"))["t"] or Decimal("0")
    by_region = {}
    for row in qs.values("lot__region__code").annotate(t=Sum("net_weight_kg")):
        by_region[row["lot__region__code"]] = str(row["t"] or Decimal("0"))
    return {"value": _dec(total), "by_region": by_region}


def _q_settlement_paid_kes(region, season):
    from apps.harvest.models import PaymentInstruction
    qs = PaymentInstruction.objects.filter(status="confirmed")
    if region is not None:
        qs = qs.filter(region=region)
    if season is not None:
        qs = qs.filter(settlement_line__settlement__lot__season_crop__season=season)
    total = qs.aggregate(t=Sum("amount"))["t"] or Decimal("0")
    by_region = {}
    for row in qs.values("region__code").annotate(t=Sum("amount")):
        by_region[row["region__code"]] = str(row["t"] or Decimal("0"))
    return {"value": _dec(total), "by_region": by_region}


def _q_stock_value(region, season):
    from apps.inputs.models import StockBalance, StockMovement
    balances = StockBalance.objects.select_related("store__region", "item")
    if region is not None:
        balances = balances.filter(store__region=region)
    total = Decimal("0")
    by_region = {}
    for balance in balances:
        cost = (StockMovement.objects.filter(item=balance.item, store=balance.store,
                                            unit_cost__isnull=False)
                .order_by("-moved_at").values_list("unit_cost", flat=True).first())
        value = balance.quantity_on_hand * _dec(cost or 0)
        total += value
        code = balance.store.region.code if balance.store_id else "?"
        by_region[code] = str(_dec(by_region.get(code, "0")) + value)
    return {"value": total, "by_region": by_region}


INDICATOR_QUERIES = {
    "youths_registered": _q_youths_registered,
    "youths_trained": _q_youths_trained,
    "groups_active": _q_groups_active,
    "reports_submitted": _q_reports_submitted,
    "reports_on_time_pct": _q_reports_on_time_pct,
    "harvest_kg": _q_harvest_kg,
    "settlement_paid_kes": _q_settlement_paid_kes,
    "stock_value": _q_stock_value,
}


def compute_indicator_values(indicator, region=None, season=None):
    """Dispatch an Indicator to its ORM query. Returns {"value", "by_region"}.

    The value is a Decimal (or int for counts); ``by_region`` maps region
    codes to values. Unknown ``source_query_key`` raises ValueError.
    """
    query = INDICATOR_QUERIES.get(indicator.source_query_key)
    if query is None:
        raise ValueError(f"Unknown indicator source_query_key: "
                         f"{indicator.source_query_key!r}")
    return query(region, season)


def _accounting_totals(region=None, season=None):
    """System-locked accounting totals for the figures block."""
    from apps.accounting.models import JournalLine
    totals = {}
    for code in ("4000", "4100", "5000", "5100", "2200"):
        lines = JournalLine.objects.filter(account__code=code)
        if region is not None:
            lines = lines.filter(region=region)
        if season is not None:
            lines = lines.filter(season=season)
        debit = lines.aggregate(t=Sum("debit"))["t"] or Decimal("0")
        credit = lines.aggregate(t=Sum("credit"))["t"] or Decimal("0")
        totals[f"gl_{code}"] = str(_dec(credit - debit) if code in ("4000", "4100")
                                  else _dec(debit - credit))
    return totals


def _jsonable_figures(figures):
    """Decimals -> strings so the locked figures block is JSON-safe."""
    out = {}
    for key, result in figures.items():
        value = result["value"]
        out[key] = {
            "value": str(value),
            "by_region": {k: str(v) for k, v in (result.get("by_region") or {}).items()},
        }
    return out


# -- AI adapter -----------------------------------------------------------
class AiReportAdapter:
    """Narrative-only AI adapter. Mock mode (default) builds a templated
    narrative using ONLY the supplied figures — no invented numbers."""

    model_name = "mock-template"

    def __init__(self, *, mock_mode=None, provider_url=None, provider_key=None,
                 model=None):
        self.provider_url = provider_url or _env("AI_PROVIDER_URL", "")
        self.provider_key = provider_key or _env("AI_PROVIDER_KEY", "")
        self.model = model or _env("AI_PROVIDER_MODEL", "default")
        if mock_mode is None:
            flag = str(_env("AI_MOCK_MODE", "true")).strip().lower()
            mock_mode = not (flag == "false" and self.provider_url and self.provider_key)
        self.mock_mode = bool(mock_mode)
        if not self.mock_mode:
            self.model_name = self.model

    def generate_narrative(self, figures, report_type, language="en"):
        if self.mock_mode:
            return self._mock_narrative(figures, report_type)
        import requests
        prompt = self._build_prompt(figures, report_type)
        try:
            resp = requests.post(
                self.provider_url,
                json={"model": self.model, "prompt": prompt,
                      "figures": figures},
                headers={"Authorization": f"Bearer {self.provider_key}",
                         "Content-Type": "application/json"},
                timeout=30,
            )
        except requests.RequestException as exc:
            raise AiAdapterError(f"AI provider unreachable: {exc}") from exc
        if resp.status_code != 200:
            raise AiAdapterError(f"AI provider returned HTTP {resp.status_code}")
        narrative = (resp.json() or {}).get("narrative") or (resp.json() or {}).get("text") or ""
        if not narrative.strip():
            raise AiAdapterError("AI provider returned an empty narrative")
        return self._validate_numbers(narrative, figures)

    @staticmethod
    def _build_prompt(figures, report_type):
        lines = [f"- {key}: {value['value']}" for key, value in figures.items()]
        return ("Write a short donor/management report narrative using ONLY "
                "the figures below. Do not introduce any other numbers.\n"
                f"Report type: {report_type}\n" + "\n".join(lines))

    @staticmethod
    def _figure_numbers(figures):
        """Every numeric token the system is allowed to cite."""
        allowed = set()
        for result in figures.values():
            for raw in [result.get("value")] + list((result.get("by_region") or {}).values()):
                try:
                    allowed.add(str(_dec(raw).normalize()))
                    allowed.add(str(_dec(raw)))
                except Exception:  # noqa: BLE001
                    continue
        return allowed

    def _validate_numbers(self, narrative, figures):
        """Reject narratives citing numbers that are not in the figures.

        Falls back to the mock template (safe, figures-only) instead of
        failing the draft — the hallucinated text never reaches a reader.
        """
        allowed = self._figure_numbers(figures)
        for token in _NUMBER_RE.findall(narrative):
            normalised = str(_dec(token.replace(",", "")).normalize())
            if normalised not in allowed and token.replace(",", "") not in allowed:
                logger.warning("AI narrative cited unapproved figure %s; "
                               "falling back to template", token)
                return self._mock_narrative(figures, "donor")
        return narrative

    @staticmethod
    def _mock_narrative(figures, report_type):
        def val(key):
            return (figures.get(key) or {}).get("value", "0")

        sentences = [
            f"This {report_type} report covers {val('youths_registered')} registered youths "
            f"in {val('groups_active')} active groups.",
            f"{val('youths_trained')} youths completed training, and "
            f"{val('reports_submitted')} reports were submitted, "
            f"{val('reports_on_time_pct')}% of them on time.",
            f"Harvest recorded was {val('harvest_kg')} kg, with KES "
            f"{val('settlement_paid_kes')} paid out in settlements.",
            f"Input stock on hand is valued at KES {val('stock_value')}.",
        ]
        return " ".join(sentences)


# -- draft lifecycle ------------------------------------------------------
def generate_report_draft(*, report_type, period_start, period_end, region=None,
                          prepared_by, ai_adapter=None, season=None):
    """Compute + lock figures first, then ask the AI for narrative only.

    Any adapter error fails closed: narrative stays empty, status stays
    ``draft``, and the error is recorded in ``prompt_log``.
    """
    figures = {}
    for indicator in Indicator.objects.all():
        try:
            figures[indicator.code] = compute_indicator_values(indicator, region, season)
        except ValueError:
            logger.warning("Skipping indicator %s: unknown source_query_key",
                           indicator.code)
    for key in INDICATOR_QUERIES:
        if key not in figures:
            figures[key] = INDICATOR_QUERIES[key](region, season)
    figures.update({key: {"value": value, "by_region": {}}
                    for key, value in _accounting_totals(region, season).items()})
    locked = _jsonable_figures(figures)
    adapter = ai_adapter or AiReportAdapter()
    narrative = ""
    prompt_log = {"model": adapter.model_name, "figures_locked": True,
                  "figure_keys": sorted(locked.keys())}
    try:
        narrative = adapter.generate_narrative(locked, report_type)
        prompt_log["status"] = "ok"
    except Exception as exc:  # noqa: BLE001 - fail closed
        logger.exception("AI narrative generation failed; draft kept without narrative")
        prompt_log["status"] = "error"
        prompt_log["error"] = str(exc)
        narrative = ""
    with transaction.atomic():
        draft = ReportDraft.objects.create(
            report_type=report_type, period_start=period_start, period_end=period_end,
            region=region, status="draft", figures=locked, narrative=narrative,
            ai_model=adapter.model_name, prompt_log=prompt_log,
            prepared_by=prepared_by)
    return draft


def sign_off_report(draft, user):
    """Maker-checker: the preparer cannot sign off their own report."""
    if draft.prepared_by_id == user.pk:
        raise InvalidTransition("The preparer cannot sign off their own report")
    if draft.status not in ("draft", "in_review"):
        raise InvalidTransition(
            f"Cannot sign off a report in status {draft.status!r}")
    draft.status = "signed_off"
    draft.signed_off_by = user
    draft.signed_off_at = timezone.now()
    draft.save(update_fields=["status", "signed_off_by", "signed_off_at", "updated_at"])
    return draft


def send_report(draft, user):
    """Send only from ``signed_off``; publishes an outbox event."""
    if draft.status != "signed_off":
        raise InvalidTransition(
            f"Cannot send a report in status {draft.status!r}; sign-off required")
    draft.status = "sent"
    draft.sent_at = timezone.now()
    draft.save(update_fields=["status", "sent_at", "updated_at"])
    publish_outbox("report.sent", draft, {
        "report_type": draft.report_type,
        "period_start": str(draft.period_start),
        "period_end": str(draft.period_end),
        "region": draft.region.code if draft.region_id else None,
        "sent_by": str(user.pk),
    })
    return draft
