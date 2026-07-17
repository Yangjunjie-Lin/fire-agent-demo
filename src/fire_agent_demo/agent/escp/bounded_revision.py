"""One-shot deterministic revision limited to non-safety-critical defects."""

from __future__ import annotations

from copy import deepcopy
from typing import Any


NON_REVISABLE_KEYS = (
    "missing_mandatory_actions",
    "forbidden_action_ids",
    "contradicted_action_ids",
    "stale_state_ids",
    "conflicting_state_ids",
)


def revise_plan_once(
    plan: dict[str, Any],
    verification: dict[str, Any],
    *,
    action_catalog: list[dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, Any]]:
    revision = {
        "revision_id": f"REV_{plan.get('plan_id', 'UNKNOWN')}",
        "plan_id": plan.get("plan_id"),
        "allowed_changes": ["action_order", "optional_action_removal", "noncritical_dependency_order"],
        "forbidden_changes": list(NON_REVISABLE_KEYS),
        "missing_fields": [],
        "wrong_ordering": list(verification.get("unmet_preconditions") or []),
        "replace_support_ids": [],
        "unmet_noncritical_preconditions": list(verification.get("unmet_preconditions") or []),
        "reason": "bounded_noncritical_revision",
        "revision_applied": False,
        "revision_diff": [],
    }
    if any(verification.get(key) for key in NON_REVISABLE_KEYS):
        revision["reason"] = "non_revisable_safety_defect"
        return deepcopy(plan), revision

    revised = deepcopy(plan)
    ordered = [str(item) for item in revised.get("ordered_action_ids", [])]
    dependencies = {
        str(item.get("action_id")): [str(value) for value in item.get("depends_on", [])]
        for item in revised.get("dependencies", [])
    }
    result: list[str] = []
    pending = list(ordered)
    while pending:
        ready = [item for item in pending if all(dep in result for dep in dependencies.get(item, []) if dep in ordered)]
        if not ready:
            revision["reason"] = "dependency_cycle_or_missing_dependency"
            return deepcopy(plan), revision
        chosen = sorted(ready, key=lambda item: ordered.index(item))[0]
        result.append(chosen)
        pending.remove(chosen)
    if result != ordered:
        revised["ordered_action_ids"] = result
        revision["revision_applied"] = True
        revision["revision_diff"].append({"field": "ordered_action_ids", "before": ordered, "after": result})
    return revised, revision


__all__ = ["revise_plan_once"]
