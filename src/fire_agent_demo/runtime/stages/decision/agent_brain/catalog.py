"""Deterministic action space and safety envelope for Agent Brain v3."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from fire_agent_demo.runtime.stages.decision.agent_brain.service import (
    ACTION_CANONICAL_IDS,
    SAFETY_MANDATORY_ACTION_IDS,
)

ALLOWED_UNCERTAINTY_TYPES = (
    "human_confirmation_required",
    "dynamic_state_uncertain",
    "evidence_gap",
    "location_uncertain",
    "occupancy_uncertain",
    "route_uncertain",
    "equipment_state_uncertain",
)


def _records(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def build_action_catalog(
    deterministic_brain: dict[str, Any],
) -> list[dict[str, Any]]:
    """Convert deterministic candidates into immutable selectable definitions."""

    risk = deterministic_brain.get("risk_assessment")
    risk_level = (
        str(risk.get("risk_level") or "unknown")
        if isinstance(risk, dict)
        else "unknown"
    )
    catalog: list[dict[str, Any]] = []
    seen: set[str] = set()
    source_candidates = _records(
        deterministic_brain.get("action_catalog_candidates")
    ) or _records(deterministic_brain.get("candidate_actions"))
    for candidate in source_candidates:
        action_id = str(candidate.get("action_id") or "").strip()
        if not action_id or action_id in seen:
            continue
        seen.add(action_id)
        definition = deepcopy(candidate)
        definition.update(
            {
                "action_id": action_id,
                "title_key": ACTION_CANONICAL_IDS.get(
                    action_id, action_id.removeprefix("ACT_").lower()
                ),
                "allowed_risk_levels": [risk_level],
                "required_evidence_topics": list(
                    candidate.get("evidence_topics") or []
                ),
                "prohibited_when": [],
                "real_world_execution": False,
            }
        )
        catalog.append(definition)
    return catalog


def mandatory_action_ids(
    deterministic_brain: dict[str, Any],
    action_catalog: list[dict[str, Any]],
) -> list[str]:
    """Return safety-mandatory candidates that the model may not remove."""

    available = {str(item.get("action_id") or "") for item in action_catalog}
    mandatory = available.intersection(SAFETY_MANDATORY_ACTION_IDS)
    if deterministic_brain.get("requires_human_confirmation"):
        mandatory.update(
            action_id
            for action_id in available
            if action_id == "ACT_REQUEST_HUMAN_CONFIRMATION"
        )
    return sorted(mandatory)


def build_decision_envelope(
    *,
    behavior_payload: dict[str, Any],
    deterministic_brain: dict[str, Any],
) -> dict[str, Any]:
    """Build the complete deterministic authority envelope sent to the model."""

    catalog = build_action_catalog(deterministic_brain)
    registry = deterministic_brain.get("evidence_registry")
    if not isinstance(registry, dict):
        registry = {}
    blocked = deepcopy(_records(deterministic_brain.get("blocked_actions")))
    confirmations = deepcopy(
        _records(deterministic_brain.get("missing_confirmations"))
    )
    forbidden = sorted(
        {
            str(item.get("blocked_action_id") or item.get("action_id") or "")
            for item in blocked
            if item.get("blocked_action_id") or item.get("action_id")
        }
    )
    confirmation_ids = sorted(
        {
            str(item.get("confirmation_id") or "")
            for item in confirmations
            if item.get("confirmation_id")
        }
    )
    state = deterministic_brain.get("dynamic_state_used")
    routing = behavior_payload.get("routing_decision")
    if not isinstance(routing, dict):
        routing = behavior_payload.get("routing_plan")
    return {
        "incident": deepcopy(behavior_payload.get("structured_incident") or {}),
        "risk_assessment": deepcopy(
            deterministic_brain.get("risk_assessment") or {}
        ),
        "routing_plan": deepcopy(routing if isinstance(routing, dict) else {}),
        "authoritative_situation_summary": deepcopy(
            deterministic_brain.get("situation_summary") or {}
        ),
        "evidence_registry": deepcopy(registry),
        "dynamic_state": deepcopy(state if isinstance(state, dict) else {}),
        "action_catalog": catalog,
        "mandatory_actions": mandatory_action_ids(deterministic_brain, catalog),
        "forbidden_action_ids": forbidden,
        "mandatory_blocked_actions": blocked,
        "mandatory_confirmation_ids": confirmation_ids,
        "allowed_rule_ids": sorted(str(item) for item in registry.get("rule_ids", [])),
        "allowed_evidence_ids": sorted(
            str(item) for item in registry.get("evidence_ids", [])
        ),
        "allowed_state_ids": sorted(
            str(item) for item in registry.get("state_ids", [])
        ),
        "allowed_uncertainty_types": list(ALLOWED_UNCERTAINTY_TYPES),
        "safety_constraints": [
            "Only action_id values from action_catalog may be selected.",
            "Mandatory actions, blocks, and confirmations cannot be removed.",
            "Risk level and deterministic safety thresholds are immutable.",
            "HITL and final release remain deterministic external gates.",
            "real_world_execution_allowed is always false.",
        ],
    }


__all__ = [
    "ALLOWED_UNCERTAINTY_TYPES",
    "build_action_catalog",
    "build_decision_envelope",
    "mandatory_action_ids",
]
