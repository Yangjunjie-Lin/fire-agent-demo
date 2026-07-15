"""Build a structured briefing from safety-gated pipeline fields only."""

from __future__ import annotations

from typing import Any

from fire_agent_demo.composition.identifier_formatter import copy_records


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _collect_evidence_references(
    actions: list[dict[str, Any]], blocked: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    references: dict[str, dict[str, Any]] = {}
    for action in actions + blocked:
        action_id = str(
            action.get("action_id") or action.get("blocked_action_id") or ""
        )
        for key, kind in (
            ("supporting_rule_ids", "rule"),
            ("supporting_evidence_chunk_ids", "evidence_chunk"),
        ):
            for identifier in _list(action.get(key)):
                source_id = str(identifier or "")
                if not source_id:
                    continue
                record = references.setdefault(
                    source_id,
                    {
                        "source_id": source_id,
                        "reference_type": kind,
                        "supports_action_ids": [],
                    },
                )
                if action_id and action_id not in record["supports_action_ids"]:
                    record["supports_action_ids"].append(action_id)
    return list(references.values())


def build_structured_briefing(
    *,
    canonical_input: dict[str, Any],
    routing_plan: dict[str, Any],
    agent_output: dict[str, Any],
    safety_result: dict[str, Any],
    hitl_result: dict[str, Any],
) -> dict[str, Any]:
    """Copy approved/blocked/confirmation fields without adding facts."""

    approved = copy_records(safety_result.get("approved_candidate_actions"))
    blocked = copy_records(safety_result.get("blocked_actions_enforced"))
    confirmations = copy_records(hitl_result.get("confirmation_tasks"))
    if not confirmations:
        confirmations = copy_records(safety_result.get("required_confirmations"))
    # Render deterministic facts only. Model reasoning remains audit-only in
    # the Agent Brain output and is never translated into a safety fact.
    situation = _dict(
        agent_output.get("deterministic_situation_summary")
        or agent_output.get("situation_summary")
    )
    evidence_used = _dict(agent_output.get("evidence_used"))
    dynamic_state = _dict(agent_output.get("dynamic_state_used"))
    evidence_references = _collect_evidence_references(approved, blocked)

    return {
        "stage": "deterministic_structured_briefing_v1",
        "scenario": {
            "raw_input": canonical_input.get("raw_input"),
            "normalized_text": canonical_input.get("normalized_text"),
        },
        "situation_assessment": dict(situation),
        "assistive_actions": approved,
        "blocked_actions": blocked,
        "pending_confirmations": confirmations,
        "evidence_gaps": copy_records(agent_output.get("evidence_gaps")),
        "evidence_basis": {
            "references": evidence_references,
            "top_rules": copy_records(evidence_used.get("top_rules")),
            "top_evidence": copy_records(evidence_used.get("top_evidence")),
        },
        "dynamic_state": dict(dynamic_state),
        "routing_context": {
            "stage": routing_plan.get("stage"),
            "selected_tools": copy_records(routing_plan.get("selected_tools")),
            "routing_decisions": copy_records(
                routing_plan.get("routing_decisions")
            ),
            "deferred_tools": copy_records(routing_plan.get("deferred_tools")),
            "blocked_tools": ["field_actuation"],
            "degraded_mode": dict(_dict(routing_plan.get("degraded_mode"))),
        },
        "safety_boundary": {
            "safety_status": safety_result.get("status"),
            "hitl_status": hitl_result.get("status"),
            "real_world_execution_allowed": False,
            "composer_can_change_actions": False,
            "composer_can_change_gate": False,
        },
    }
