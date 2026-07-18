"""Deterministic rule-conflict detection and bounded resolution."""

from __future__ import annotations

from typing import Any


def _source(rule: dict[str, Any]) -> dict[str, Any]:
    return rule.get("source") if isinstance(rule.get("source"), dict) else {}


def _specificity(rule: dict[str, Any]) -> int:
    scope = rule.get("scope") if isinstance(rule.get("scope"), dict) else {}
    return sum(len(value) for value in scope.values() if isinstance(value, list))


def rules_conflict(left: dict[str, Any], right: dict[str, Any]) -> bool:
    left_id, right_id = str(left.get("rule_id")), str(right.get("rule_id"))
    if right_id in left.get("conflicts_with", []) or left_id in right.get("conflicts_with", []):
        return True
    same_action = str(left.get("action") or "").strip().lower() == str(right.get("action") or "").strip().lower()
    opposed = {left.get("deontic_type"), right.get("deontic_type")} == {"must", "must_not"}
    return bool(same_action and opposed)


def resolve_rule_conflict(
    left: dict[str, Any],
    right: dict[str, Any],
    *,
    jurisdiction: str | None = None,
) -> dict[str, Any]:
    if not rules_conflict(left, right):
        return {"conflict_detected": False, "resolution_status": "not_required", "selected_rule_id": None, "rejected_rule_id": None, "requires_human_confirmation": False, "reason": "no_conflict"}

    left_id, right_id = str(left.get("rule_id")), str(right.get("rule_id"))
    if right_id in left.get("exception_to", []):
        winner, loser, reason = left, right, "explicit_exception"
    elif left_id in right.get("exception_to", []):
        winner, loser, reason = right, left, "explicit_exception"
    elif right_id in left.get("supersedes", []):
        winner, loser, reason = left, right, "explicit_supersession"
    elif left_id in right.get("supersedes", []):
        winner, loser, reason = right, left, "explicit_supersession"
    else:
        candidates = [left, right]
        if jurisdiction:
            matching = [item for item in candidates if _source(item).get("jurisdiction") == jurisdiction]
            if len(matching) == 1:
                winner = matching[0]
                loser = right if winner is left else left
                reason = "jurisdiction"
                return {"conflict_detected": True, "resolution_status": "resolved", "selected_rule_id": winner["rule_id"], "rejected_rule_id": loser["rule_id"], "requires_human_confirmation": False, "reason": reason}
        scored = []
        for item in candidates:
            source = _source(item)
            scored.append(((int(source.get("authority_rank") or 0), _specificity(item), str(source.get("effective_from") or "")), item))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        if scored[0][0] == scored[1][0]:
            return {"conflict_detected": True, "resolution_status": "unresolved", "selected_rule_id": None, "rejected_rule_id": None, "requires_human_confirmation": True, "reason": "deterministic_precedence_tie"}
        winner, loser, reason = scored[0][1], scored[1][1], "authority_specificity_effective_date"

    return {"conflict_detected": True, "resolution_status": "resolved", "selected_rule_id": winner["rule_id"], "rejected_rule_id": loser["rule_id"], "requires_human_confirmation": False, "reason": reason}
