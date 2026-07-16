"""Bounded candidate plan generation from the deterministic catalog only."""

from __future__ import annotations

import hashlib
from typing import Any


def _plan_id(actions: list[str], suffix: str) -> str:
    return "PLAN_" + hashlib.sha256((suffix + "|" + "|".join(actions)).encode()).hexdigest()[:12].upper()


def generate_candidate_plans(
    *,
    action_catalog: list[dict[str, Any]],
    selected_actions: list[dict[str, Any]],
    mandatory_action_ids: list[str],
    forbidden_action_ids: list[str],
    max_candidates: int = 3,
    max_depth: int = 6,
) -> list[dict[str, Any]]:
    catalog = {str(item.get("action_id")): item for item in action_catalog if item.get("action_id")}
    forbidden = set(forbidden_action_ids)
    mandatory = [item for item in mandatory_action_ids if item in catalog and item not in forbidden]
    selected = [str(item.get("action_id")) for item in selected_actions if str(item.get("action_id")) in catalog and str(item.get("action_id")) not in forbidden]
    base = list(dict.fromkeys(mandatory + selected))[:max_depth]
    candidates = [base]
    safe_optional = [item for item in catalog if item not in forbidden and item not in base]
    if safe_optional and len(candidates) < max_candidates:
        candidates.append((base + safe_optional[:1])[:max_depth])
    if len(base) > len(mandatory) and len(candidates) < max_candidates:
        candidates.append(list(dict.fromkeys(mandatory + base[: max(1, len(mandatory))]))[:max_depth])
    unique = []
    for index, actions in enumerate(candidates):
        if not actions or actions in unique:
            continue
        unique.append(actions)
    return [
        {"plan_id": _plan_id(actions, str(index)), "ordered_action_ids": actions, "dependencies": [{"action_id": action_id, "depends_on": list(catalog[action_id].get("dependencies") or [])} for action_id in actions], "preconditions": [{"action_id": action_id, "preconditions": list(catalog[action_id].get("preconditions") or [])} for action_id in actions], "support_coverage": 0.0, "unresolved_uncertainties": [], "estimated_cost": {"action_count": len(actions), "real_world_execution_allowed": False}, "requires_human_confirmation": any(bool(catalog[action_id].get("requires_human_confirmation")) for action_id in actions)}
        for index, actions in enumerate(unique[:max_candidates], start=1)
    ]
