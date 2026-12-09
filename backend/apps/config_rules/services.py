"""Rules engine (37): resolution, safe formula evaluation, snapshots.
Never eval() stored/user text. Money uses Decimal."""
from decimal import Decimal, InvalidOperation
from django.utils import timezone
from .models import ConfigVersion, RuleSnapshot

class FormulaError(ValueError):
    pass

def evaluate(node, variables):
    """Whitelist expression tree: add/sub/mul/div/min/max/round/if/lookup."""
    if not isinstance(node, dict):
        raise FormulaError("Formula node must be an object")
    if "const" in node:
        try: return Decimal(str(node["const"]))
        except InvalidOperation as e: raise FormulaError(f"Bad constant {node['const']}") from e
    if "var" in node:
        if node["var"] not in variables: raise FormulaError(f"Unknown variable {node['var']}")
        return Decimal(str(variables[node["var"]]))
    if "lookup" in node:
        table = node["lookup"].get("table", {}); key = str(variables.get(node["lookup"].get("key_var", ""), ""))
        if key not in table: raise FormulaError(f"Lookup miss {key}")
        return Decimal(str(table[key]))
    op, args = node.get("op"), node.get("args", [])
    vals = [evaluate(a, variables) for a in args]
    if op == "add": return sum(vals, Decimal("0"))
    if op == "sub": return vals[0] - sum(vals[1:], Decimal("0"))
    if op == "mul":
        r = Decimal("1")
        for v in vals: r *= v
        return r
    if op == "div":
        if vals[1] == 0: raise FormulaError("Division by zero")
        return vals[0] / vals[1]
    if op == "min": return min(vals)
    if op == "max": return max(vals)
    if op == "round": return vals[0].quantize(Decimal("0.01"))
    if op == "if":
        cond = node.get("cond"); return vals[0] if evaluate(cond, variables) else vals[1]
    raise FormulaError(f"Unknown op {op}")

def resolve(key, *, region=None, season_crop=None, group=None, on_date=None):
    """Walk group -> season_crop -> region -> project; return (value, provenance)."""
    on_date = on_date or timezone.now().date()
    scopes = []
    if group: scopes.append({"scope_type": "group", "group": group})
    if season_crop: scopes.append({"scope_type": "season_crop", "season_crop": season_crop})
    if region: scopes.append({"scope_type": "region", "region": region})
    scopes.append({"scope_type": "project"})
    for scope in scopes:
        filt = {"setting__key": key, "status": "approved", "scope_type": scope["scope_type"],
                "effective_from__lte": on_date}
        for k in ("region", "season_crop", "group"):
            if k in scope:
                filt[k] = scope[k]
        v = (ConfigVersion.objects.filter(**filt)
             .filter(models_Q_effective_to(on_date)).order_by("-effective_from").first())
        if v: return v.value, {"scope": scope["scope_type"], "version_id": str(v.id)}
    return None, {"scope": None, "version_id": None}

def models_Q_effective_to(on_date):
    from django.db.models import Q
    return Q(effective_to__isnull=True) | Q(effective_to__gte=on_date)

def snapshot(context_type, context_id, resolved_dict):
    import uuid
    return RuleSnapshot.objects.create(id=uuid.uuid4(), context_type=context_type,
        context_id=str(context_id), resolved=resolved_dict)


class ConfigApprovalError(ValueError):
    pass


def approve_config_version(version, approver):
    """draft/pending_approval -> approved (maker-checker vs created_by).
    Approving supersedes other approved versions of the same setting+scope."""
    from django.db import transaction
    from django.utils import timezone

    if version.status not in ("draft", "pending_approval"):
        raise ConfigApprovalError(f"ConfigVersion is {version.status}, cannot approve")
    creator = version.created_by
    if creator is not None and getattr(creator, "pk", None) == getattr(approver, "pk", None):
        raise ConfigApprovalError("Maker-checker: the user who created a config version cannot approve it")
    with transaction.atomic():
        others = ConfigVersion.objects.filter(
            setting=version.setting, scope_type=version.scope_type,
            region=version.region, season_crop=version.season_crop,
            group=version.group, status="approved").exclude(pk=version.pk)
        others.update(status="superseded")
        version.status = "approved"
        version.approved_by = approver
        version.approved_at = timezone.now()
        version.save(update_fields=["status", "approved_by", "approved_at", "updated_at", "version"])
    return version
