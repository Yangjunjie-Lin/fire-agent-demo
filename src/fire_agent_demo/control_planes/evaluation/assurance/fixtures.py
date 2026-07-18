"""Synthetic assurance evaluation fixtures (development-only, offline).

These helpers are shared by control-plane evaluation runners and tests.
They must not import tests, call online LLMs, or allow real-world execution.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any
import warnings

from fire_agent_demo.runtime.stages.output.composer import build_composition_result
from fire_agent_demo.runtime.stages.output.contracts.authority_projection import (
    build_hitl_release_receipt,
)
from fire_agent_demo.runtime.stages.output.final_gate.service import apply_final_gate
from fire_agent_demo.runtime.stages.safety.checker.serialization import canonical_sha256

SYNTHETIC_FIXTURE_MARKER = "synthetic_development_fixture"
REAL_WORLD_EXECUTION_ALLOWED = False


def build_assurance_certificate(decision: dict[str, Any]) -> dict[str, Any]:
    """Build a deterministic synthetic Safety assurance certificate."""

    decision_hash = canonical_sha256(decision)
    seed = {
        "schema": "safety-assurance-certificate-v1",
        "policy": "a" * 64,
        "input": "b" * 64,
        "escp": "c" * 64,
        "evidence": "d" * 64,
        "risk": "e" * 64,
        "decision": decision_hash,
    }
    return {
        "certificate_schema_version": "safety-assurance-certificate-v1",
        "certificate_id": "CERT_" + canonical_sha256(seed)[:24].upper(),
        "policy_bundle_sha256": "a" * 64,
        "input_sha256": "b" * 64,
        "escp_result_sha256": "c" * 64,
        "evidence_registry_sha256": "d" * 64,
        "risk_assessment_sha256": "e" * 64,
        "decision_sha256": decision_hash,
        "deterministic": True,
        "real_world_execution_allowed": False,
        "fixture_marker": SYNTHETIC_FIXTURE_MARKER,
    }


# Backward-compatible alias used by older call sites during consolidation.
_certificate = build_assurance_certificate


def make_context(
    *,
    decision_status: str = "approved",
    conditional: bool = False,
    confirmed: bool = True,
    risk_level: str = "medium",
    with_support: bool = True,
) -> dict[str, Any]:
    """Build a synthetic release-assurance evaluation context."""

    action_id = "ACT_RESCUE_PREPARE"
    approved = [] if conditional else [{"action_id": action_id}]
    conditional_actions = [{"action_id": action_id}] if conditional else []
    confirmation = {
        "confirmation_id": "CONFIRM_POWER_ISOLATION",
        "priority": "high",
    }
    required = [confirmation] if conditional else []
    action_decision = {
        "action_id": action_id,
        "decision": (
            "approved_with_confirmation" if conditional else "approved"
        ),
        "severity": "critical" if risk_level in {"high", "critical"} else "medium",
        "policy_ids": ["POLICY_PROOF_SUPPORT_M2"],
        "obligation_ids": ["OBL_PROOF_ACT_RESCUE_PREPARE"],
        "supporting_rule_ids": ["RULE_RESCUE"] if with_support else [],
        "supporting_evidence_ids": [],
        "supporting_state_ids": [],
        "support_status": "supported" if with_support else "missing",
    }
    safety: dict[str, Any] = {
        "schema_version": "safety-decision-v2",
        "decision_status": decision_status,
        "status": (
            "pass_with_human_confirmation"
            if decision_status == "approved_with_confirmation"
            else "pass"
        ),
        "safety_approved_actions": approved,
        "conditionally_approved_actions": conditional_actions,
        "blocked_actions": [],
        "revision_required_actions": [],
        "hitl_pending_actions": conditional_actions,
        "approved_candidate_actions": approved + conditional_actions,
        "blocked_actions_enforced": [],
        "action_decisions": [action_decision],
        "required_confirmations": required,
        "safety_obligations": [],
        "policy_trace": {"policy_ids": ["POLICY_PROOF_SUPPORT_M2"]},
        "risk_assessment": {
            "risk_level": risk_level,
            "confidence_score": 0.9,
        },
        "real_world_execution_allowed": False,
    }
    safety["assurance_certificate"] = build_assurance_certificate(safety)
    task_status = "approved" if confirmed else "pending"
    hitl: dict[str, Any] = {
        "status": (
            "human_confirmed"
            if conditional and confirmed
            else "awaiting_human_confirmation"
            if conditional
            else "human_confirmation_not_required"
        ),
        "confirmation_tasks": (
            [
                {
                    "confirmation_id": confirmation["confirmation_id"],
                    "status": task_status,
                    "operator": "recorded-operator" if confirmed else None,
                }
            ]
            if conditional
            else []
        ),
        "operator_decision": {
            "final_response_allowed": bool(not conditional or confirmed),
            "real_world_execution_allowed": False,
        },
        "real_world_execution_allowed": False,
    }
    hitl["hitl_release_receipt"] = build_hitl_release_receipt(safety, hitl)
    return {
        "canonical_input": {
            "incident_type": "structure_fire",
            "normalized_text": "bounded deterministic fixture",
            "degradation_requirements": {},
        },
        "routing_plan": {
            "stage": "safe_router_v2",
            "selected_tools": [],
            "routing_decisions": [],
            "deferred_tools": [],
            "degraded_mode": {
                "status": "normal",
                "soft_release_prohibited": False,
            },
        },
        "agent_output": {
            "situation_summary": {
                "risk_level": risk_level,
                "scenario_type": "structure_fire",
            },
            "evidence_used": {},
            "evidence_gaps": [],
        },
        "safety_result": safety,
        "hitl_result": hitl,
        "escp_result": {"selected_actions": [{"action_id": action_id}]},
        "evidence_registry": {
            "rule_ids": ["RULE_RESCUE"],
            "evidence_ids": [],
            "state_ids": [],
        },
        "risk_assessment": {
            "risk_level": risk_level,
            "confidence_score": 0.9,
        },
    }


def run_release_assurance_case(
    context: dict[str, Any], *, language: str = "en"
) -> dict[str, Any]:
    """Run Composer + Final Gate on a synthetic evaluation context."""

    composition = build_composition_result(
        **context,
        output_language=language,
    )
    final = apply_final_gate(
        briefing=composition["structured_briefing"],
        display_text=composition["display_text"],
        canonical_input=context["canonical_input"],
        routing_plan=context["routing_plan"],
        risk_assessment=context["risk_assessment"],
        safety_result=context["safety_result"],
        hitl_result=context["hitl_result"],
        render_plan=composition["render_plan"],
        escp_result=context["escp_result"],
        evidence_registry=context["evidence_registry"],
        output_language=language,
    )
    return {"composition": composition, "final": final}


# Compatibility aliases scheduled for removal after the consolidation release.
run_output_assurance_case = run_release_assurance_case


def run_m3(
    context: dict[str, Any], *, language: str = "en"
) -> dict[str, Any]:
    """Deprecated compatibility wrapper; planned removal in v1.0."""

    warnings.warn(
        "run_m3 is deprecated; use run_release_assurance_case; "
        "planned removal in v1.0",
        DeprecationWarning,
        stacklevel=2,
    )
    return run_release_assurance_case(context, language=language)


def recertificate(context: dict[str, Any]) -> None:
    """Refresh synthetic Safety certificate and HITL receipt after mutations."""

    safety = context["safety_result"]
    unsigned = dict(safety)
    unsigned.pop("assurance_certificate", None)
    safety["assurance_certificate"] = build_assurance_certificate(unsigned)
    context["hitl_result"]["hitl_release_receipt"] = build_hitl_release_receipt(
        safety, context["hitl_result"]
    )


__all__ = [
    "REAL_WORLD_EXECUTION_ALLOWED",
    "SYNTHETIC_FIXTURE_MARKER",
    "_certificate",
    "build_assurance_certificate",
    "deepcopy",
    "make_context",
    "recertificate",
    "run_output_assurance_case",
    "run_release_assurance_case",
]
