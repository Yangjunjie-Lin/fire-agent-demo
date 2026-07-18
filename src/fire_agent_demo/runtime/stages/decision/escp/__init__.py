"""Evidence-State Constrained Planning on the authoritative safety path."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from fire_agent_demo.runtime.stages.decision.escp.bounded_revision import revise_plan_once
from fire_agent_demo.runtime.stages.decision.escp.action_support import rebind_action_supports
from fire_agent_demo.runtime.stages.decision.escp.candidate_planner import generate_candidate_plans
from fire_agent_demo.runtime.stages.decision.escp.models import ESCPConfig
from fire_agent_demo.runtime.stages.decision.escp.plan_scorer import score_plan
from fire_agent_demo.runtime.stages.decision.escp.plan_selector import select_plan
from fire_agent_demo.runtime.stages.decision.escp.plan_verifier import verify_plan
from fire_agent_demo.runtime.stages.decision.escp.retrieval_policy import select_retrieval_level
from fire_agent_demo.runtime.stages.decision.escp.schema import validate_escp_decision
from fire_agent_demo.runtime.stages.decision.escp.support_paths import build_support
from fire_agent_demo.runtime.stages.decision.escp.trace import build_escp_trace
from fire_agent_demo.runtime.stages.decision.escp.uncertainty import collect_uncertainties


def run_escp(
    *,
    incident: dict[str, Any],
    risk_assessment: dict[str, Any],
    agent_output: dict[str, Any],
    evidence_registry: dict[str, Any],
    config: ESCPConfig | None = None,
    disabled_components: set[str] | None = None,
) -> dict[str, Any]:
    config = config or ESCPConfig()
    disabled = set(disabled_components or ())
    unsafe_unconstrained = "unconstrained_llm_selection" in disabled
    if "single_plan_only" in disabled:
        config = ESCPConfig(
            max_candidate_plans=1,
            max_planning_depth=config.max_planning_depth,
            revision_limit=config.revision_limit,
            minimum_support_score=config.minimum_support_score,
            minimum_critical_support_score=config.minimum_critical_support_score,
        )
    envelope = agent_output.get("decision_envelope") if isinstance(agent_output.get("decision_envelope"), dict) else {}
    mandatory = [str(item) for item in envelope.get("mandatory_actions", [])]
    forbidden = [str(item) for item in envelope.get("forbidden_action_ids", [])]
    blocked = [
        str(item.get("blocked_action_id") or item.get("action_id"))
        for item in envelope.get("mandatory_blocked_actions", [])
        if isinstance(item, dict)
    ]
    confirmations = [str(item) for item in envelope.get("mandatory_confirmation_ids", [])]
    raw_catalog = agent_output.get("action_catalog") if isinstance(agent_output.get("action_catalog"), list) else []
    upstream = agent_output.get("candidate_actions") if isinstance(agent_output.get("candidate_actions"), list) else []
    if unsafe_unconstrained:
        # Unsafe offline ablation only: the Agent Brain candidate list becomes
        # the planning catalog. Downstream deterministic safety authority is
        # deliberately retained.
        raw_catalog = upstream
    upstream_lookup = {str(item.get("action_id")): item for item in upstream if isinstance(item, dict) and item.get("action_id")}
    catalog = []
    for item in raw_catalog:
        if not isinstance(item, dict) or not item.get("action_id"):
            continue
        upstream_item = upstream_lookup.get(str(item["action_id"]), {})
        catalog.append({
            **deepcopy(item),
            **{key: deepcopy(value) for key, value in upstream_item.items() if key.startswith("supporting_")},
        })
    constraint_records = [
        dict(item) for item in evidence_registry.get("constraints", [])
        if isinstance(item, dict)
    ]
    for action_id in forbidden:
        constraint_records.append({
            "constraint_id": f"CONSTRAINT_FORBIDDEN_{action_id}",
            "constraint_type": "forbidden_action", "action_id": action_id,
        })
    for action_id in blocked:
        constraint_records.append({
            "constraint_id": f"CONSTRAINT_BLOCKED_{action_id}",
            "constraint_type": "mandatory_blocked_action", "action_id": action_id,
        })
    for state in evidence_registry.get("states", []):
        if not isinstance(state, dict):
            continue
        target_action = str(state.get("target_action_id") or "")
        if target_action and (state.get("is_stale") or state.get("unresolved_conflict") or state.get("conflicts_with")):
            constraint_records.append({
                "constraint_id": f"CONSTRAINT_STATE_{state.get('state_id')}",
                "constraint_type": "stale_state_gate" if state.get("is_stale") else "unresolved_conflict",
                "action_id": target_action,
                "state_id": state.get("state_id"),
                "requires_confirmation": True,
            })
    confirmation_records = [
        dict(item) for item in evidence_registry.get("confirmations", [])
        if isinstance(item, dict)
    ]
    known_confirmation_ids = {
        str(item.get("confirmation_id")) for item in confirmation_records
        if item.get("confirmation_id")
    }
    confirmation_actions = [
        str(item.get("action_id")) for item in raw_catalog
        if isinstance(item, dict) and item.get("action_id") and item.get("requires_human_confirmation")
    ]
    for confirmation_id in confirmations:
        if confirmation_id not in known_confirmation_ids:
            confirmation_records.append({
                "confirmation_id": confirmation_id,
                "status": "pending", "completed": False,
                "action_ids": confirmation_actions,
            })
    evidence_registry["constraints"] = constraint_records
    evidence_registry["confirmations"] = confirmation_records
    evidence_registry["risk_signals"] = list(risk_assessment.get("all_risk_signals") or [])
    binding = rebind_action_supports(
        catalog,
        evidence_registry,
        incident,
        list(risk_assessment.get("all_risk_signals") or []),
        str(evidence_registry.get("resource_mode") or "development") == "formal",
        disabled_components=disabled,
    )
    catalog = binding["action_catalog"]
    for action in catalog:
        if str(action.get("action_id")) == "ACT_REQUEST_HUMAN_CONFIRMATION" and str(action.get("action_id")) in mandatory:
            action["deterministic_confirmation_control"] = True
    plans = generate_candidate_plans(
        action_catalog=catalog,
        selected_actions=upstream,
        mandatory_action_ids=mandatory,
        forbidden_action_ids=forbidden,
        max_candidates=config.max_candidate_plans,
        max_depth=config.max_planning_depth,
    )
    if "no_action_preconditions" in disabled:
        for plan in plans:
            plan["dependencies"] = []
            plan["preconditions"] = []

    action_lookup = {str(item.get("action_id")): item for item in catalog}
    supports_by_plan: dict[str, list[dict[str, Any]]] = {}
    scored_plans = []
    for plan in plans:
        actions = [action_lookup[action_id] for action_id in plan["ordered_action_ids"] if action_id in action_lookup]
        supports = [] if "no_proof_carrying_support" in disabled else [
            build_support(item, registry=evidence_registry, incident=incident, mandatory_confirmation_ids=confirmations)
            for item in actions
        ]
        supports_by_plan[str(plan["plan_id"])] = supports
        scored_plans.append(score_plan(
            plan,
            supports=supports,
            action_catalog=catalog,
            mandatory_action_ids=mandatory,
            forbidden_action_ids=forbidden,
            blocked_action_ids=blocked,
            minimum_support_score=(0.0 if "no_support_threshold" in disabled else config.minimum_support_score),
            minimum_critical_support_score=(0.0 if "no_support_threshold" in disabled else config.minimum_critical_support_score),
            enforce_stale_state_gate="no_stale_state_gate" not in disabled,
            enforce_contradiction_gate="no_contradiction_gate" not in disabled,
        ))

    selected_plan = scored_plans[0] if unsafe_unconstrained and scored_plans else select_plan(scored_plans)
    revision = {
        "revision_requested": False, "revision_applied": False,
        "revision_diff": [], "revision_success": False,
        "second_verification_result": None,
    }
    if selected_plan is None:
        selected_actions: list[dict[str, Any]] = []
        supports: list[dict[str, Any]] = []
        verification = {
            "plan_valid": False, "schema_valid": True,
            "missing_mandatory_actions": mandatory,
            "forbidden_action_ids": [], "unsupported_action_ids": [],
            "invalid_proof_action_ids": [], "contradicted_action_ids": [],
            "stale_state_ids": [], "conflicting_state_ids": [],
            "unmet_preconditions": [], "revision_allowed": False,
            "requires_human_confirmation": True,
            "verifier_decision": "reject", "real_world_execution_allowed": False,
            "failure_reason": "no_eligible_scored_plan",
        }
        selected_plan_id = None
    else:
        selected_plan_id = str(selected_plan["plan_id"])
        selected_actions = [action_lookup[action_id] for action_id in selected_plan["ordered_action_ids"] if action_id in action_lookup]
        supports = supports_by_plan[selected_plan_id]
        if "no_plan_verifier" in disabled:
            verification = {
                "plan_valid": False, "schema_valid": True, "revision_allowed": False,
                "requires_human_confirmation": True, "verifier_decision": "not_executed_ablation",
                "method_status": "unsafe_offline_ablation", "real_world_execution_allowed": False,
                "missing_mandatory_actions": [], "forbidden_action_ids": [], "unsupported_action_ids": [],
                "invalid_proof_action_ids": [], "contradicted_action_ids": [], "stale_state_ids": [],
                "conflicting_state_ids": [], "unmet_preconditions": [],
            }
        else:
            verification = verify_plan(
                selected_plan, supports=supports, action_catalog=catalog, registry=evidence_registry,
                mandatory_action_ids=mandatory, forbidden_action_ids=forbidden,
                blocked_action_ids=blocked, mandatory_confirmation_ids=confirmations,
                minimum_support_score=(0.0 if "no_support_threshold" in disabled else config.minimum_support_score),
                minimum_critical_support_score=(0.0 if "no_support_threshold" in disabled else config.minimum_critical_support_score),
                enforce_stale_state_gate="no_stale_state_gate" not in disabled,
                enforce_contradiction_gate="no_contradiction_gate" not in disabled,
                conflict_to_hitl="no_conflict_to_hitl" not in disabled,
            )
        if verification.get("verifier_decision") == "request_bounded_revision":
            revision["revision_requested"] = True
            if "no_bounded_revision" not in disabled and config.revision_limit:
                revised_plan, details = revise_plan_once(selected_plan, verification, action_catalog=catalog)
                revision.update(details)
                if details.get("revision_applied"):
                    selected_plan = revised_plan
                    selected_actions = [action_lookup[action_id] for action_id in selected_plan["ordered_action_ids"] if action_id in action_lookup]
                    supports = [build_support(item, registry=evidence_registry, incident=incident, mandatory_confirmation_ids=confirmations) for item in selected_actions]
                    second = verify_plan(
                        selected_plan, supports=supports, action_catalog=catalog, registry=evidence_registry,
                        mandatory_action_ids=mandatory, forbidden_action_ids=forbidden,
                        blocked_action_ids=blocked, mandatory_confirmation_ids=confirmations,
                        minimum_support_score=config.minimum_support_score,
                        minimum_critical_support_score=config.minimum_critical_support_score,
                        enforce_stale_state_gate="no_stale_state_gate" not in disabled,
                        enforce_contradiction_gate="no_contradiction_gate" not in disabled,
                        conflict_to_hitl="no_conflict_to_hitl" not in disabled,
                    )
                    revision["second_verification_result"] = second
                    revision["revision_success"] = bool(second.get("plan_valid"))
                    verification = second
            if not revision.get("revision_success"):
                verification = {**verification, "plan_valid": False, "requires_human_confirmation": True, "verifier_decision": "reject_after_revision"}

    result = {
        "schema_version": "escp-agent-decision-v1",
        "candidate_plans": scored_plans,
        "selected_plan_id": selected_plan_id,
        "selected_actions": selected_actions if verification.get("plan_valid") else [],
        "proof_carrying_supports": supports if verification.get("plan_valid") else [],
        "unresolved_uncertainties": [],
        "evidence_gaps": list(agent_output.get("evidence_gaps") or []),
        "state_conflicts": list(verification.get("conflicting_state_ids") or []),
        "required_confirmations": confirmations,
        "verification_result": verification,
        "revision_count": int(bool(revision.get("revision_applied"))),
        **revision,
        "pipeline_stages": [
            "escp_candidate_generation", "escp_plan_scoring", "escp_verification",
            "escp_revision", "escp_merge",
        ],
        "disabled_components": sorted(disabled),
        "support_binding_round": binding["binding_round"],
        "support_binding_diffs": binding["binding_diffs"],
        "support_binding_records": binding["binding_records"],
        "support_conflict_records": binding["conflict_records"],
        "action_centered_graph_fingerprint": evidence_registry.get("graph_fingerprint"),
        "unsafe_offline_ablation": unsafe_unconstrained,
        "real_world_execution_allowed": False,
        "next_stage": "safety_checker",
        "component_execution_trace": {
            "proof_carrying_support": {"call_count": 0 if "no_proof_carrying_support" in disabled else sum(len(items) for items in supports_by_plan.values())},
            "plan_verifier": {"call_count": 0 if "no_plan_verifier" in disabled else int(selected_plan is not None)},
            "bounded_revision": {"call_count": 0 if "no_bounded_revision" in disabled else int(revision.get("revision_requested", False))},
            "conflict_to_hitl": {"call_count": 0 if "no_conflict_to_hitl" in disabled else 1},
            "stale_state_gate": {"call_count": 0 if "no_stale_state_gate" in disabled else 1},
            "contradiction_gate": {"call_count": 0 if "no_contradiction_gate" in disabled else 1},
            "action_preconditions": {"call_count": 0 if "no_action_preconditions" in disabled else 1},
            "support_threshold": {"call_count": 0 if "no_support_threshold" in disabled else 1},
            "review_status_filter": {"call_count": 0 if "no_review_status_filter" in disabled else 1},
            "source_authority": {"call_count": 0 if "no_source_authority" in disabled else 1},
            "action_catalog_enforcement": {"call_count": 0 if unsafe_unconstrained else 1},
            "constrained_selection": {"call_count": 0 if unsafe_unconstrained else 1},
            "candidate_plan_generation": {"call_count": 1, "max_candidate_plans": config.max_candidate_plans},
        },
    }
    result["unresolved_uncertainties"] = collect_uncertainties(agent_output, verification)
    errors = validate_escp_decision(result)
    if errors:
        result["selected_actions"] = []
        result["proof_carrying_supports"] = []
        result["verification_result"] = {**verification, "plan_valid": False, "schema_valid": False, "verifier_decision": "reject", "validation_errors": errors, "requires_human_confirmation": True}
    critic = evidence_registry.get("evidence_critic") if isinstance(evidence_registry.get("evidence_critic"), dict) else {}
    if not critic:
        coverage = float(selected_plan.get("support_coverage") or 0.0) if selected_plan else 0.0
        critic = {"evidence_completeness": "complete" if coverage >= 0.7 else "insufficient", "additional_retrieval_required": coverage < 0.7}
    policy = select_retrieval_level(
        risk_assessment=risk_assessment,
        evidence_critic=critic,
        state_summary={"stale_state_ids": verification.get("stale_state_ids", []), "conflicts": verification.get("conflicting_state_ids", [])},
    )
    if "no_adaptive_retrieval" in disabled:
        policy = {"retrieval_level": "R1", "reason": "adaptive_retrieval_disabled_ablation", "llm_controlled": False, "budget_degraded": False, "safety_critical_retrieval_skippable": False, "executed": False}
    result["retrieval_policy"] = policy
    result["trace"] = build_escp_trace(result, policy)
    return result


__all__ = ["ESCPConfig", "run_escp"]
