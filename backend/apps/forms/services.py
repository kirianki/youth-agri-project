"""Obligation generation is idempotent (UQ on assignment+owner+due_date)."""
import calendar
import re
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .models import ReportingObligation

ALLOWED_QUESTION_TYPES = {
    "text", "number", "decimal", "boolean", "single_choice", "multi_choice",
    "date", "photo", "gps", "signature", "barcode", "calculated",
}


def iter_schema_questions(schema):
    """Yield every question dict from a form schema (design §36).

    Schema shape: ``{"sections": [{"questions": [...]}, ...]}``; a flat
    ``{"questions": [...]}`` schema is also accepted.
    """
    if not isinstance(schema, dict):
        return
    for q in schema.get("questions", []) or []:
        if isinstance(q, dict):
            yield q
    for section in schema.get("sections", []) or []:
        if isinstance(section, dict):
            for q in section.get("questions", []) or []:
                if isinstance(q, dict):
                    yield q


def _question_is_relevant(question, answers):
    """Evaluate a question's ``relevant_when`` skip logic.

    Supported shapes (all optional; absent means always relevant)::

        {"question": "<key>", "equals": <value>}
        {"key": "<key>", "equals": <value>} / {"question_key": ...}
        {"question": "<key>", "in": [<values>]} / {"values": [...]}
        {"depends_on": "<key>", "values": [...]}
        {"all": [<cond>, ...]} / {"any": [...]} / {"not": <cond>}
        {"<key>": <value>}  (single-key mapping = equals)

    An unresolvable reference (unknown question) counts as not relevant.
    """
    rule = question.get("relevant_when")
    if not rule:
        return True
    if not isinstance(rule, dict):
        return True
    return _eval_relevance(rule, answers)


def _eval_relevance(rule, answers):
    if "all" in rule:
        return all(_eval_relevance(c, answers) for c in rule["all"])
    if "any" in rule:
        return any(_eval_relevance(c, answers) for c in rule["any"])
    if "not" in rule:
        return not _eval_relevance(rule["not"], answers)
    key = rule.get("question") or rule.get("key") or rule.get("question_key") or rule.get("depends_on")
    if key is None:
        # Single-key mapping {"<question_key>": <expected>} means equals.
        items = [(k, v) for k, v in rule.items() if k not in ("equals", "value", "in", "values")]
        if len(items) == 1:
            key, expected = items[0]
            return answers.get(key) == expected
        return True
    if key not in answers:
        return False
    actual = answers.get(key)
    if "equals" in rule:
        return actual == rule["equals"]
    if "value" in rule:
        return actual == rule["value"]
    allowed = rule.get("in", rule.get("values"))
    if allowed is not None:
        return actual in allowed
    return actual not in (None, "", False)


def _is_missing(value):
    return value is None or (isinstance(value, str) and value.strip() == "") or value == []


def _validate_one(question, value, errors):
    """Validate a single (relevant) answer; append to ``errors`` per key."""
    key = question["key"]
    qtype = question.get("type", "text")
    label = question.get("label") or key
    if qtype not in ALLOWED_QUESTION_TYPES:
        errors[key] = [f"Unknown question type '{qtype}' for '{label}'."]
        return
    if _is_missing(value):
        return  # Missing is handled by the required check in the caller.
    choices = question.get("choices") or []
    choice_values = [c.get("value", c) if isinstance(c, dict) else c for c in choices]
    if qtype == "text":
        if not isinstance(value, str):
            errors[key] = [f"'{label}' must be text."]
        else:
            if question.get("min_length") is not None and len(value) < int(question["min_length"]):
                errors[key] = [f"'{label}' is too short."]
            if question.get("max_length") is not None and len(value) > int(question["max_length"]):
                errors[key] = [f"'{label}' is too long."]
    elif qtype in ("number", "decimal", "calculated"):
        try:
            num = Decimal(str(value))
        except (InvalidOperation, ValueError, TypeError):
            errors[key] = [f"'{label}' must be a number."]
            return
        if qtype == "number" and num != num.to_integral_value():
            errors[key] = [f"'{label}' must be a whole number."]
            return
        for bound, bound_key in (("min", "minimum"), ("max", "maximum")):
            if question.get(bound) is not None:
                try:
                    limit = Decimal(str(question[bound]))
                except (InvalidOperation, ValueError):
                    continue
                if bound == "min" and num < limit:
                    errors[key] = [f"'{label}' must be at least {limit}."]
                if bound == "max" and num > limit:
                    errors[key] = [f"'{label}' must be at most {limit}."]
    elif qtype == "boolean":
        if not isinstance(value, bool):
            errors[key] = [f"'{label}' must be yes or no (true/false)."]
    elif qtype == "single_choice":
        if choice_values and value not in choice_values:
            errors[key] = [f"'{label}' must be one of: {', '.join(str(c) for c in choice_values)}."]
    elif qtype == "multi_choice":
        if not isinstance(value, list):
            errors[key] = [f"'{label}' must be a list of choices."]
        elif choice_values:
            bad = [v for v in value if v not in choice_values]
            if bad:
                errors[key] = [f"'{label}' has invalid choices: {', '.join(str(b) for b in bad)}."]
    elif qtype == "date":
        try:
            parsed = date.fromisoformat(str(value)[:10])
        except ValueError:
            errors[key] = [f"'{label}' must be a date (YYYY-MM-DD)."]
            return
        if question.get("min") and str(parsed) < str(question["min"]):
            errors[key] = [f"'{label}' must be on or after {question['min']}."]
        if question.get("max") and str(parsed) > str(question["max"]):
            errors[key] = [f"'{label}' must be on or before {question['max']}."]
    elif qtype == "photo":
        if not isinstance(value, (str, dict)):
            errors[key] = [f"'{label}' must be a photo reference."]
        elif isinstance(value, str) and value.strip() == "":
            errors[key] = [f"'{label}' must be a photo reference."]
    elif qtype == "gps":
        if isinstance(value, dict):
            try:
                lat, lng = Decimal(str(value["lat"])), Decimal(str(value["lng"]))
            except (KeyError, InvalidOperation, ValueError, TypeError):
                errors[key] = [f"'{label}' must have latitude and longitude."]
                return
            if not (-90 <= lat <= 90 and -180 <= lng <= 180):
                errors[key] = [f"'{label}' is outside valid coordinates."]
        elif isinstance(value, str):
            if not re.fullmatch(r"-?\d+(\.\d+)?\s*,\s*-?\d+(\.\d+)?", value.strip()):
                errors[key] = [f"'{label}' must be 'latitude, longitude'."]
        else:
            errors[key] = [f"'{label}' must be GPS coordinates."]
    elif qtype in ("signature", "barcode"):
        if not isinstance(value, str) or not value.strip():
            errors[key] = [f"'{label}' must not be empty."]


def validate_submission_answers(form_version, answers):
    """Re-validate answers server-side against the form schema.

    Client-side validation is UX only; this is authoritative. Raises
    ``rest_framework.exceptions.ValidationError`` with a dict of
    ``{question_key: [messages]}``. A required question skipped by
    ``relevant_when`` is not an error.

    Returns the list of required *photo* question keys that have no answer
    yet — those do not fail validation; instead the submission is created
    with status ``received_media_pending`` and the photos are collected
    afterwards (see youth media upload).
    """
    answers = answers or {}
    if not isinstance(answers, dict):
        raise ValidationError({"answers": ["Answers must be an object keyed by question key."]})
    errors = {}
    missing_photos = []
    for question in iter_schema_questions(form_version.schema or {}):
        key = question.get("key")
        if not key:
            continue
        if not _question_is_relevant(question, answers):
            continue
        value = answers.get(key)
        if _is_missing(value):
            if question.get("required"):
                if question.get("type") == "photo":
                    missing_photos.append(key)
                else:
                    errors[key] = [f"'{question.get('label') or key}' is required."]
            continue
        _validate_one(question, value, errors)
    if errors:
        raise ValidationError(errors)
    return missing_photos


def required_photo_keys(form_version, answers=None):
    """Required photo question keys that are relevant for ``answers``."""
    answers = answers or {}
    out = []
    for question in iter_schema_questions(form_version.schema or {}):
        if question.get("type") == "photo" and question.get("required") and question.get("key"):
            if _question_is_relevant(question, answers):
                out.append(question["key"])
    return out


def _parse_date(value, default):
    if value is None:
        return default
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return default


def _month_add(base, months):
    month = base.month - 1 + months
    year = base.year + month // 12
    month = month % 12 + 1
    day = min(base.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


_WEEKDAYS = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
             "friday": 4, "saturday": 5, "sunday": 6}


def expand_schedule_rule(assignment, start_date, end_date):
    """Expand an assignment's ``schedule_rule`` into due dates.

    Rule fields (design §36)::

        {frequency: weekly|daily|fortnightly|monthly|growth_stage|custom,
         interval, anchor_date, weekday, grace_days, ...}

    Returns a list of ``{"due_date": date, "grace_until": date}`` sorted by
    due date, clipped to ``[start_date, end_date]``. ``grace_days`` defaults
    to 3. Unknown frequencies fall back to weekly.
    """
    rule = assignment.schedule_rule or {}
    frequency = (rule.get("frequency") or "weekly").lower()
    try:
        interval = max(1, int(rule.get("interval") or 1))
    except (TypeError, ValueError):
        interval = 1
    try:
        grace_days = max(0, int(rule.get("grace_days", 3)))
    except (TypeError, ValueError):
        grace_days = 3
    anchor = _parse_date(rule.get("anchor_date"), assignment.starts_on)
    due_dates = []

    if frequency == "custom":
        for raw in rule.get("due_dates", rule.get("dates", [])) or []:
            try:
                due_dates.append(date.fromisoformat(str(raw)[:10]))
            except ValueError:
                continue
    elif frequency == "growth_stage":
        season_crop = getattr(assignment, "season_crop", None)
        if season_crop is not None:
            from apps.seasons.models import CropCalendarEntry
            entries = CropCalendarEntry.objects.filter(
                season_crop=season_crop).order_by("expected_start")
            due_dates = [e.expected_start for e in entries]
        if not due_dates:
            frequency = "weekly"  # Fall back when no calendar exists.
    if frequency in ("custom", "growth_stage") and due_dates:
        pass  # Explicit dates already collected above.
    elif frequency == "daily":
        current = max(anchor, start_date)
        # Align to the anchor cadence.
        offset = (current - anchor).days % interval
        if offset:
            current += timedelta(days=interval - offset)
        while current <= end_date:
            due_dates.append(current)
            current += timedelta(days=interval)
    elif frequency in ("weekly", "fortnightly"):
        weekday = rule.get("weekday")
        if isinstance(weekday, str):
            weekday = _WEEKDAYS.get(weekday.strip().lower(), anchor.weekday())
        elif isinstance(weekday, int) and 0 <= weekday <= 6:
            pass
        else:
            weekday = anchor.weekday()
        step_weeks = interval * (2 if frequency == "fortnightly" else 1)
        first = anchor
        shift = (weekday - first.weekday()) % 7
        first += timedelta(days=shift)
        while first < start_date:
            first += timedelta(weeks=step_weeks)
        while first <= end_date:
            due_dates.append(first)
            first += timedelta(weeks=step_weeks)
    elif frequency == "monthly":
        day = rule.get("day_of_month") or anchor.day
        try:
            day = int(day)
        except (TypeError, ValueError):
            day = anchor.day
        current = date(anchor.year, anchor.month, min(day, calendar.monthrange(anchor.year, anchor.month)[1]))
        while current < start_date:
            current = _month_add(current, interval)
            current = date(current.year, current.month, min(day, calendar.monthrange(current.year, current.month)[1]))
        while current <= end_date:
            due_dates.append(current)
            nxt = _month_add(current, interval)
            current = date(nxt.year, nxt.month, min(day, calendar.monthrange(nxt.year, nxt.month)[1]))
    else:  # Unknown frequency -> weekly from anchor.
        current = max(anchor, start_date)
        shift = (anchor.weekday() - current.weekday()) % 7
        current += timedelta(days=shift)
        while current <= end_date:
            due_dates.append(current)
            current += timedelta(weeks=interval)

    out = []
    for due in sorted(set(due_dates)):
        if start_date <= due <= end_date:
            out.append({"due_date": due, "grace_until": due + timedelta(days=grace_days)})
    return out


def generate_obligations(assignment, *, days_ahead=60, start_date=None, end_date=None):
    """Expand an assignment's schedule and create obligations idempotently.

    Owners depend on scope: ``group`` -> that group; ``youth`` -> that
    youth; ``region`` -> every group in the region plus region youths with
    no active group membership; ``season_crop`` -> every active plot
    allocation for that season/crop. Each owner gets one obligation per
    due date via the existing ``get_or_create`` helper, so re-running is
    safe. Returns the number of obligations newly created.
    """
    from apps.land.models import PlotAllocation
    from apps.people.models import Group, GroupMembership, Youth

    start = start_date or timezone.now().date()
    end = end_date or (start + timedelta(days=days_ahead))
    due_dates = expand_schedule_rule(assignment, start, end)
    if not due_dates:
        return 0
    rule = assignment.schedule_rule or {}
    try:
        grace_days = max(0, int(rule.get("grace_days", 3)))
    except (TypeError, ValueError):
        grace_days = 3
    owners = []
    scope = assignment.scope_type
    if scope == "group" and assignment.group_id:
        owners.append({"group": assignment.group})
    elif scope == "youth" and assignment.youth_id:
        owners.append({"youth": assignment.youth})
    elif scope == "region" and assignment.region_id:
        region = assignment.region
        for group in Group.objects.filter(region=region, is_deleted=False):
            owners.append({"group": group})
        grouped_youth_ids = GroupMembership.objects.filter(
            group__region=region, left_on__isnull=True).values_list("youth_id", flat=True)
        for youth in Youth.objects.filter(region=region, is_deleted=False).exclude(pk__in=grouped_youth_ids):
            owners.append({"youth": youth})
    elif scope == "season_crop" and assignment.season_crop_id:
        for alloc in PlotAllocation.objects.filter(
                season_crop=assignment.season_crop, status="active").select_related("group", "youth"):
            owner = {"plot_allocation": alloc}
            if alloc.group_id:
                owner["group"] = alloc.group
            if alloc.youth_id:
                owner["youth"] = alloc.youth
            owners.append(owner)
    else:  # Unknown/partial scope: fall back to whatever owner is set.
        owner = {}
        if assignment.group_id:
            owner["group"] = assignment.group
        if assignment.youth_id:
            owner["youth"] = assignment.youth
        if owner:
            owners.append(owner)
    if not owners:
        return 0
    created = 0
    for due in due_dates:
        batch = []
        for owner in owners:
            region = owner.get("region")
            if region is None:
                if owner.get("group") is not None:
                    region = owner["group"].region
                elif owner.get("youth") is not None:
                    region = owner["youth"].region
                elif assignment.region_id:
                    region = assignment.region
                elif assignment.season_crop_id:
                    region = assignment.season_crop.region
            if region is None:
                continue
            batch.append({
                "group": owner.get("group"),
                "youth": owner.get("youth"),
                "plot_allocation": owner.get("plot_allocation"),
                "season_crop": assignment.season_crop if assignment.season_crop_id else None,
                "region": region,
                "due_date": due["due_date"],
                "grace_days": grace_days,
            })
        created += generate_obligations_for_assignment(assignment, batch)
    return created

def generate_obligations_for_assignment(assignment, owners):
    """owners: list of dicts {group, youth, plot_allocation, season_crop, region, due_date, grace_days}."""
    created = 0
    for o in owners:
        _, was_created = ReportingObligation.objects.get_or_create(
            assignment=assignment, group=o.get("group"), youth=o.get("youth"),
            due_date=o["due_date"],
            defaults={"plot_allocation": o.get("plot_allocation"), "season_crop": o.get("season_crop"),
                      "region": o["region"], "grace_until": o["due_date"] + timedelta(days=o.get("grace_days", 3))})
        created += 1 if was_created else 0
    return created
def sweep_obligation_statuses():
    today = timezone.now().date()
    n1 = ReportingObligation.objects.filter(status="upcoming", due_date__lte=today).update(status="due")
    n2 = ReportingObligation.objects.filter(status="due", grace_until__lt=today).update(status="overdue")
    return {"due": n1, "overdue": n2}
