"""Deterministic atomic-rule applicability evaluator."""

from __future__ import annotations

from datetime import date
from typing import Any

SCOPE_FIELDS = {
    "building_types": ("building_type", "building_types"),
    "incident_types": ("incident_type", "incident_types", "scenario_type"),
    "hazards": ("hazards", "hazard_flags", "risk_signals"),
    "equipment_types": ("equipment_types", "equipment"),
    "actor_types": ("actor_types", "actors"),
}


def _values(incident: dict[str, Any], names: tuple[str, ...]) -> set[str]:
    result: set[str] = set()
    for name in names:
        value = incident.get(name)
        if isinstance(value, list):
            result.update(str(item).lower() for item in value)
        elif value is not None:
            result.add(str(value).lower())
    return result


def _predicate(predicate: dict[str, Any], incident: dict[str, Any]) -> bool | None:
    field = str(predicate.get("field") or "")
    if not field or field not in incident:
        return None
    actual = incident[field]
    operator = str(predicate.get("operator") or "eq")
    expected = predicate.get("value")
    if operator == "eq":
        return actual == expected
    if operator == "ne":
        return actual != expected
    if operator == "in":
        return actual in (expected if isinstance(expected, list) else [expected])
    if operator == "contains":
        return expected in (actual if isinstance(actual, (list, str, dict)) else [])
    if operator in {"gt", "gte", "lt", "lte"}:
        try:
            left, right = float(actual), float(expected)
        except (TypeError, ValueError):
            return None
        return {"gt": left > right, "gte": left >= right, "lt": left < right, "lte": left <= right}[operator]
    return None


def evaluate_rule_applicability(
    rule: dict[str, Any],
    incident: dict[str, Any],
    *,
    at_date: date | str | None = None,
) -> dict[str, Any]:
    reasons: list[str] = []
    missing: list[str] = []
    source = rule.get("source") if isinstance(rule.get("source"), dict) else {}
    when = date.today() if at_date is None else (date.fromisoformat(at_date) if isinstance(at_date, str) else at_date)
    start = source.get("effective_from")
    end = source.get("effective_to")
    if start is None:
        missing.append("source.effective_from")
    elif when < date.fromisoformat(str(start)):
        return {"status": "not_applicable", "applicable": False, "reasons": ["rule_not_yet_effective"], "missing_conditions": []}
    if end is not None and when > date.fromisoformat(str(end)):
        return {"status": "not_applicable", "applicable": False, "reasons": ["rule_expired"], "missing_conditions": []}

    scope = rule.get("scope") if isinstance(rule.get("scope"), dict) else {}
    for scope_key, incident_keys in SCOPE_FIELDS.items():
        required = {str(item).lower() for item in scope.get(scope_key, [])}
        if not required:
            continue
        actual = _values(incident, incident_keys)
        if not actual:
            missing.append(scope_key)
        elif not required & actual:
            return {"status": "not_applicable", "applicable": False, "reasons": [f"scope_mismatch:{scope_key}"], "missing_conditions": missing}
        else:
            reasons.append(f"scope_match:{scope_key}")

    condition = rule.get("condition") if isinstance(rule.get("condition"), dict) else {}
    all_values = [_predicate(item, incident) for item in condition.get("all", []) if isinstance(item, dict)]
    any_values = [_predicate(item, incident) for item in condition.get("any", []) if isinstance(item, dict)]
    not_values = [_predicate(item, incident) for item in condition.get("not", []) if isinstance(item, dict)]
    if any(value is False for value in all_values) or (any_values and all(value is False for value in any_values)) or any(value is True for value in not_values):
        return {"status": "not_applicable", "applicable": False, "reasons": reasons + ["condition_not_satisfied"], "missing_conditions": missing}
    if any(value is None for value in all_values + any_values + not_values):
        missing.append("condition_fields")

    if missing:
        return {"status": "unknown", "applicable": None, "reasons": reasons, "missing_conditions": sorted(set(missing))}
    return {"status": "applicable", "applicable": True, "reasons": reasons or ["unrestricted_scope"], "missing_conditions": []}
