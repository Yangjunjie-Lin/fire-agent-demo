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
    upstream = list(dict.fromkeys(mandatory + selected))[:max_depth]

    def evidence_key(action_id: str) -> tuple[int, int, str]:
        item = catalog[action_id]
        support_count = sum(
            len(item.get(key) or [])
            for key in (
                "supporting_rule_ids",
                "supporting_evidence_chunk_ids",
                "supporting_state_ids",
                "supporting_triple_ids",
                "supporting_graph_path_ids",
            )
        )
        raw_priority = item.get("priority")
        priority_order = {"immediate": 0, "critical": 0, "high": 1, "medium": 2, "low": 3}
        try:
            priority = int(raw_priority)
        except (TypeError, ValueError):
            priority = priority_order.get(str(raw_priority or "").lower(), 999)
        return (-support_count, priority, action_id)

    allowed = [item for item in catalog if item not in forbidden]
    evidence_first = list(
        dict.fromkeys(mandatory + sorted(allowed, key=evidence_key))
    )[:max_depth]
    confirmation_first_ids = [
        action_id
        for action_id in allowed
        if catalog[action_id].get("requires_human_confirmation")
        or "confirm" in action_id.lower()
        or "refresh" in action_id.lower()
    ]
    conservative = list(
        dict.fromkeys(
            mandatory
            + confirmation_first_ids
            + [
                action_id
                for action_id in selected
                if not catalog[action_id].get("high_risk")
                and str(catalog[action_id].get("risk_level") or "").lower()
                not in {"high", "critical"}
            ]
        )
    )[:max_depth]
    candidates = [
        ("upstream", upstream),
        ("evidence_first", evidence_first),
        ("conservative_confirmation_first", conservative),
    ]
    unique: list[list[str]] = []
    named_unique: list[tuple[str, list[str]]] = []
    for strategy, actions in candidates:
        if not actions or actions in unique:
            continue
        unique.append(actions)
        named_unique.append((strategy, actions))
    return [
        {"plan_id": _plan_id(actions, strategy), "strategy": strategy, "ordered_action_ids": actions, "dependencies": [{"action_id": action_id, "depends_on": list(catalog[action_id].get("dependencies") or [])} for action_id in actions], "preconditions": [{"action_id": action_id, "preconditions": list(catalog[action_id].get("preconditions") or [])} for action_id in actions], "support_coverage": 0.0, "unresolved_uncertainties": [], "estimated_cost": {"action_count": len(actions), "real_world_execution_allowed": False}, "requires_human_confirmation": any(bool(catalog[action_id].get("requires_human_confirmation")) for action_id in actions)}
        for strategy, actions in named_unique[:max_candidates]
    ]
