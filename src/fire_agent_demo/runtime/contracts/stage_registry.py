"""Canonical runtime stage and authority contracts."""

from __future__ import annotations

from dataclasses import dataclass


CANONICAL_PIPELINE_ORDER_V1 = (
    "input_canonicalizer",
    "incident_parsing",
    "safe_router",
    "selected_module_execution",
    "risk_assessment",
    "agent_brain",
    "escp_candidate_generation",
    "escp_plan_scoring",
    "escp_verification",
    "escp_revision",
    "escp_merge",
    "safety_checker",
    "hitl_gate",
    "deterministic_composer",
    "final_gate",
)

AUTHORITY_CHAIN_V1 = (
    "input_canonicalizer",
    "incident_parsing",
    "safe_router",
    "selected_module_execution",
    "evidence_registry",
    "risk_assessment",
    "agent_brain",
    "escp",
    "safety_checker",
    "hitl_gate",
    "deterministic_composer",
    "final_gate",
)

# These names match implemented ESCP modules or component-trace identities.
# They describe internals of the top-level ``escp`` authority stage; they are
# not additional online pipeline stages.
ESCP_COMPONENT_ORDER_V1 = (
    "candidate_plan_generation",
    "plan_scoring",
    "plan_selection",
    "proof_carrying_support",
    "plan_verifier",
    "bounded_revision",
    "adaptive_retrieval",
    "merge",
)

MODEL_BACKED_ONLINE_STAGES = frozenset({"agent_brain"})

EXTERNAL_CONTROL_PLANES = {
    "pipeline_supervisor": (
        "runtime_external_control_plane",
        "not_online_action_authority",
    ),
    "deepeval": (
        "external_evaluator",
        "not_online_pipeline_stage",
        "not_action_authority",
    ),
    "resource_admin_static_refresh": (
        "offline_resource_management_plane",
        "not_online_pipeline_stage",
        "not_action_authority",
    ),
}


@dataclass(frozen=True, slots=True)
class StageResponsibilityV1:
    responsibility: tuple[str, ...]
    authority: tuple[str, ...]
    prohibited: tuple[str, ...]
    can_call_llm: bool = False
    can_create_actions: bool = False
    can_approve_actions: bool = False
    can_release_output: bool = False


STAGE_RESPONSIBILITIES_V1 = {
    "safe_router": StageResponsibilityV1(
        responsibility=(
            "scenario_classification",
            "risk_tagging",
            "evidence_and_state_requirements",
            "context_provider_routing",
        ),
        authority=("routing_requirements",),
        prohibited=(
            "call_llm",
            "create_action",
            "approve_action",
            "modify_final_output",
        ),
    ),
    "evidence_registry": StageResponsibilityV1(
        responsibility=(
            "unify_rule_evidence_state_ids",
            "provenance",
            "coverage",
            "conflicts",
            "confirmations",
        ),
        authority=("context_assurance_fusion",),
        prohibited=("select_final_action", "modify_risk", "render_user_output"),
    ),
    "risk_assessment": StageResponsibilityV1(
        responsibility=(
            "authoritative_risk_level",
            "confidence",
            "uncertainty",
            "degraded_state",
        ),
        authority=("risk_and_confidence",),
        prohibited=("llm_recalculation", "composer_modification"),
    ),
    "agent_brain": StageResponsibilityV1(
        responsibility=(
            "select_catalog_candidate_actions",
            "prioritize_candidates",
            "bind_allowlisted_evidence_and_state",
            "bounded_reasoning",
        ),
        authority=("candidate_selection_only", "handoff_to_escp"),
        prohibited=(
            "create_out_of_catalog_action",
            "modify_risk",
            "delete_mandatory_block",
            "bypass_hitl",
            "approve_final_release",
        ),
        can_call_llm=True,
    ),
    "escp": StageResponsibilityV1(
        responsibility=(
            "plan_generation",
            "scoring",
            "selection",
            "proof_support",
            "precondition_verification",
            "bounded_revision",
            "adaptive_retrieval",
            "verified_selected_actions",
        ),
        authority=("planning_and_verification", "handoff_to_safety_checker"),
        prohibited=(
            "modify_risk",
            "bypass_safety_checker",
            "render_user_output",
            "allow_real_world_execution",
        ),
    ),
    "safety_checker": StageResponsibilityV1(
        responsibility=(
            "mandatory_block_enforcement",
            "evidence_state_precondition_revalidation",
            "approve_block_or_request_revision",
        ),
        authority=("final_action_safety",),
        prohibited=(
            "approve_outside_escp_verified_selected_actions",
            "allow_real_world_execution",
        ),
        can_approve_actions=True,
    ),
    "hitl_gate": StageResponsibilityV1(
        responsibility=(
            "unresolved_confirmations",
            "human_review_tasks",
            "approve_reject_or_revision_interface_state",
        ),
        authority=("human_confirmation_state",),
        prohibited=(
            "create_action",
            "restore_safety_blocked_action",
            "allow_real_world_execution",
        ),
    ),
    "deterministic_composer": StageResponsibilityV1(
        responsibility=("structured_briefing", "deterministic_language_rendering"),
        authority=("presentation_only",),
        prohibited=(
            "call_llm",
            "create_action",
            "modify_risk",
            "restore_blocked_action",
            "modify_safety_or_hitl_authority",
        ),
    ),
    "final_gate": StageResponsibilityV1(
        responsibility=("user_visibility_filtering", "fail_closed_release"),
        authority=("output_visibility_and_release",),
        prohibited=("replan", "reassess_risk", "reapprove_action"),
        can_release_output=True,
    ),
}


@dataclass(frozen=True, slots=True)
class StageOutputContractV1:
    result_field: str
    accepted_stage_ids: frozenset[str] | None
    required_fields: tuple[str, ...] = ()


STAGE_OUTPUT_CONTRACTS_V1 = {
    "input_canonicalizer": StageOutputContractV1(
        "canonical_input",
        frozenset({"deterministic_input_canonicalization_v1"}),
    ),
    "incident_parsing": StageOutputContractV1("incident_shell", None),
    "safe_router": StageOutputContractV1(
        "routing_plan",
        frozenset({"safe_router_v2"}),
    ),
    "selected_module_execution": StageOutputContractV1(
        "behavior",
        frozenset({"behavior_route_executed_v1"}),
    ),
    "risk_assessment": StageOutputContractV1("risk_assessment", None),
    "agent_brain": StageOutputContractV1(
        "agent_output",
        None,
        (
            "candidate_actions",
            "blocked_actions",
            "missing_confirmations",
            "requires_human_confirmation",
            "action_catalog",
            "decision_envelope",
            "planning_authority",
            "next_stage",
            "real_world_execution_allowed",
        ),
    ),
    "escp_verification": StageOutputContractV1(
        "escp_result",
        None,
        (
            "schema_version",
            "candidate_plans",
            "selected_plan_id",
            "selected_actions",
            "proof_carrying_supports",
            "unresolved_uncertainties",
            "evidence_gaps",
            "state_conflicts",
            "required_confirmations",
            "verification_result",
            "revision_count",
            "retrieval_policy",
            "real_world_execution_allowed",
            "next_stage",
        ),
    ),
    "safety_checker": StageOutputContractV1(
        "safety_result",
        None,
        (
            "approved_candidate_actions",
            "blocked_actions_enforced",
            "required_confirmations",
            "actions_requiring_revision",
            "requires_human_confirmation",
            "action_authority_source",
            "real_world_execution_allowed",
        ),
    ),
    "hitl_gate": StageOutputContractV1(
        "hitl_result",
        None,
        (
            "hitl_status",
            "hitl_required",
            "confirmation_tasks",
            "requires_human_confirmation",
            "real_world_execution_allowed",
        ),
    ),
    "deterministic_composer": StageOutputContractV1(
        "composition_result",
        frozenset(
            {
                "deterministic_natural_language_composition_v1",
                "deterministic_natural_language_composition_v2",
            }
        ),
        (
            "schema_version",
            "structured_briefing",
            "render_plan",
            "rendered_views",
            "composition_audit",
            "real_world_execution_allowed",
        ),
    ),
    "final_gate": StageOutputContractV1(
        "deterministic_final_response",
        frozenset({"deterministic_final_gate_v2", "deterministic_final_gate_v3"}),
        (
            "schema_version",
            "release_status",
            "action_briefing_released",
            "minimal_safe_notice_released",
            "internal_briefing",
            "user_visible_response",
            "visible_content_unit_ids",
            "visible_actions",
            "citations",
            "release_certificate",
            "real_world_execution_allowed",
        ),
    ),
}


CANONICAL_STAGE_DISPLAY_NAMES_V1 = {
    "safe_router": "Deterministic SAFE-Router",
    "selected_module_execution": "Context Provider Execution",
    "evidence_registry": "Context Assurance Fusion",
    "safety_checker": "Deterministic Safety Assurance Engine",
    "hitl_gate": "Human Confirmation Gate",
    "deterministic_composer": "Proof-Carrying Composer",
    "final_gate": "Release Assurance Gate",
}


__all__ = [
    "AUTHORITY_CHAIN_V1",
    "CANONICAL_PIPELINE_ORDER_V1",
    "CANONICAL_STAGE_DISPLAY_NAMES_V1",
    "ESCP_COMPONENT_ORDER_V1",
    "EXTERNAL_CONTROL_PLANES",
    "MODEL_BACKED_ONLINE_STAGES",
    "STAGE_OUTPUT_CONTRACTS_V1",
    "STAGE_RESPONSIBILITIES_V1",
    "StageOutputContractV1",
    "StageResponsibilityV1",
]
