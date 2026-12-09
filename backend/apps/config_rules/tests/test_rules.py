import pytest
from datetime import date
from decimal import Decimal
from apps.config_rules.models import ConfigSetting, ConfigVersion
from apps.config_rules.services import evaluate, FormulaError, resolve, snapshot
from tests.factories import make_group, make_project_region, make_season_crop


def test_evaluate_add_mul():
    assert evaluate({"op": "add", "args": [{"const": "2"}, {"var": "x"}]}, {"x": 3}) == Decimal("5")
    assert evaluate({"op": "mul", "args": [{"const": "2"}, {"const": "3"}]}, {}) == Decimal("6")


def test_evaluate_rejects_unknown_and_div_zero():
    with pytest.raises(FormulaError): evaluate({"var": "nope"}, {})
    with pytest.raises(FormulaError): evaluate({"op": "div", "args": [{"const": "1"}, {"const": "0"}]}, {})
    with pytest.raises(FormulaError): evaluate({"op": "eval", "args": []}, {})


@pytest.mark.parametrize("node,variables,expected", [
    ({"op": "sub", "args": [{"const": "10"}, {"const": "3"}, {"const": "2"}]}, {}, Decimal("5")),
    ({"op": "div", "args": [{"const": "7"}, {"const": "2"}]}, {}, Decimal("3.5")),
    ({"op": "min", "args": [{"const": "4"}, {"const": "9"}, {"const": "2"}]}, {}, Decimal("2")),
    ({"op": "max", "args": [{"const": "4"}, {"const": "9"}, {"const": "2"}]}, {}, Decimal("9")),
    ({"op": "round", "args": [{"const": "2.346"}]}, {}, Decimal("2.35")),
    ({"op": "round", "args": [{"const": "2.344"}]}, {}, Decimal("2.34")),
    ({"op": "add", "args": [{"op": "mul", "args": [{"const": "2"}, {"const": "3"}]},
                             {"op": "sub", "args": [{"const": "10"}, {"const": "4"}]}]}, {}, Decimal("12")),
    ({"const": 7}, {}, Decimal("7")),
    ({"const": Decimal("1.5")}, {}, Decimal("1.5")),
    ({"var": "price"}, {"price": "12.5"}, Decimal("12.5")),
])
def test_evaluate_all_ops(node, variables, expected):
    assert evaluate(node, variables) == expected


@pytest.mark.parametrize("node,variables", [
    ({"op": "if", "args": [{"const": "10"}, {"const": "20"}], "cond": {"var": "flag"}}, {"flag": 1}),
])
def test_evaluate_if_true_branch(node, variables):
    assert evaluate(node, variables) == Decimal("10")


def test_evaluate_if_false_branch():
    node = {"op": "if", "args": [{"const": "10"}, {"const": "20"}], "cond": {"var": "flag"}}
    assert evaluate(node, {"flag": 0}) == Decimal("20")
    assert evaluate(node, {"flag": "0"}) == Decimal("20")


def test_evaluate_lookup_hit_and_miss():
    node = {"lookup": {"table": {"A": "1.5", "B": "2"}, "key_var": "grade"}}
    assert evaluate(node, {"grade": "A"}) == Decimal("1.5")
    assert evaluate(node, {"grade": "B"}) == Decimal("2")
    with pytest.raises(FormulaError):
        evaluate(node, {"grade": "C"})
    with pytest.raises(FormulaError):
        evaluate(node, {})


@pytest.mark.parametrize("node", ["x", 42, None, ["add"], 1.5])
def test_evaluate_non_dict_node_rejected(node):
    with pytest.raises(FormulaError):
        evaluate(node, {})


def test_evaluate_bad_constant_rejected():
    with pytest.raises(FormulaError):
        evaluate({"const": "not-a-number"}, {})
    with pytest.raises(FormulaError):
        evaluate({"const": "12.34.56"}, {})


def test_evaluate_unknown_op_rejected():
    with pytest.raises(FormulaError):
        evaluate({"op": "pow", "args": [{"const": "2"}, {"const": "3"}]}, {})
    with pytest.raises(FormulaError):
        evaluate({"op": "sqrt", "args": [{"const": "4"}]}, {})


def _setting(key="group.target_size"):
    return ConfigSetting.objects.create(key=key, value_type="integer")


def _version(setting, scope_type, value, effective_from, status="approved",
             region=None, season_crop=None, group=None, effective_to=None):
    return ConfigVersion.objects.create(
        setting=setting, scope_type=scope_type, value=value, effective_from=effective_from,
        effective_to=effective_to, status=status, region=region, season_crop=season_crop, group=group,
    )


@pytest.mark.django_db
def test_resolve_precedence_group_over_season_over_region_over_project():
    project, region = make_project_region()
    season_crop = make_season_crop(project, region)
    group = make_group(region)
    setting = _setting()
    _version(setting, "project", 10, date(2026, 1, 1))
    _version(setting, "region", 20, date(2026, 1, 1), region=region)
    _version(setting, "season_crop", 30, date(2026, 1, 1), season_crop=season_crop)
    _version(setting, "group", 40, date(2026, 1, 1), group=group)
    value, provenance = resolve("group.target_size", region=region, season_crop=season_crop, group=group)
    assert value == 40
    assert provenance["scope"] == "group"
    value, provenance = resolve("group.target_size", region=region, season_crop=season_crop)
    assert (value, provenance["scope"]) == (30, "season_crop")
    value, provenance = resolve("group.target_size", region=region)
    assert (value, provenance["scope"]) == (20, "region")
    value, provenance = resolve("group.target_size")
    assert (value, provenance["scope"]) == (10, "project")


@pytest.mark.django_db
def test_resolve_returns_none_when_nothing_configured():
    value, provenance = resolve("group.target_size")
    assert value is None
    assert provenance == {"scope": None, "version_id": None}


@pytest.mark.django_db
def test_resolve_ignores_future_effective_version():
    setting = _setting()
    _version(setting, "project", 10, date(2026, 1, 1))
    _version(setting, "project", 99, date(2027, 1, 1))
    value, _ = resolve("group.target_size", on_date=date(2026, 6, 1))
    assert value == 10
    value, _ = resolve("group.target_size", on_date=date(2027, 6, 1))
    assert value == 99


@pytest.mark.django_db
def test_resolve_ignores_expired_version():
    setting = _setting()
    _version(setting, "project", 10, date(2026, 1, 1), effective_to=date(2026, 12, 31))
    _version(setting, "project", 20, date(2026, 1, 1), effective_to=None)
    # The unexpired version wins on a date after the first one expired.
    value, _ = resolve("group.target_size", on_date=date(2027, 2, 1))
    assert value == 20


@pytest.mark.django_db
def test_resolve_only_approved_versions():
    setting = _setting()
    _version(setting, "project", 10, date(2026, 1, 1), status="approved")
    _version(setting, "project", 99, date(2026, 6, 1), status="draft")
    _version(setting, "project", 88, date(2026, 7, 1), status="pending_approval")
    value, _ = resolve("group.target_size", on_date=date(2027, 1, 1))
    assert value == 10


@pytest.mark.django_db
def test_resolve_latest_effective_from_wins_within_scope():
    setting = _setting()
    _version(setting, "project", 10, date(2026, 1, 1))
    _version(setting, "project", 20, date(2027, 1, 1))
    value, provenance = resolve("group.target_size", on_date=date(2027, 6, 1))
    assert value == 20
    assert provenance["scope"] == "project"
    assert provenance["version_id"] is not None


@pytest.mark.django_db
def test_snapshot_stores_resolved_dict():
    snap = snapshot("settlement", "STL-000001", {"inputs.recovery_mode": "deduction", "group.target_size": 10})
    assert snap.context_type == "settlement"
    assert snap.context_id == "STL-000001"
    assert snap.resolved == {"inputs.recovery_mode": "deduction", "group.target_size": 10}
    assert snap.formula_versions == {}
    snap.refresh_from_db()
    assert snap.resolved["group.target_size"] == 10
