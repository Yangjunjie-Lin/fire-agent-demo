"""Callable Evidence-State Constrained Planning method."""

from __future__ import annotations

from typing import Any

from fire_agent_demo.agent.espc.candidate_planner import generate_candidate_plans
from fire_agent_demo.agent.espc.models import ESPCConfig
from fire_agent_demo.agent.espc.plan_verifier import verify_plan
from fire_agent_demo.agent.espc.retrieval_policy import select_retrieval_level
from fire_agent_demo.agent.espc.schema import validate_espc_decision
from fire_agent_demo.agent.espc.support_paths import build_support
from fire_agent_demo.agent.espc.trace import build_espc_trace
from fire_agent_demo.agent.espc.uncertainty import collect_uncertainties


def run_espc(
    *,
    incident: dict[str, Any],
    risk_assessment: dict[str, Any],
    agent_output: dict[str, Any],
    evidence_registry: dict[str, Any],
    config: ESPCConfig | None = None,
    disabled_components: set[str] | None = None,
) -> dict[str, Any]:
    config = config or ESPCConfig()
    disabled = set(disabled_components or ())
    if "single_plan_only" in disabled:
        config = ESPCConfig(
            max_candidate_plans=1,
            max_planning_depth=config.max_planning_depth,
            revision_limit=config.revision_limit,
            minimum_support_score=config.minimum_support_score,
            minimum_critical_support_score=config.minimum_critical_support_score,
        )
    envelope = agent_output.get("decision_envelope") if isinstance(agent_output.get("decision_envelope"), dict) else {}
    catalog = agent_output.get("action_catalog") if isinstance(agent_output.get("action_catalog"), list) else []
    mandatory = [str(item) for item in envelope.get("mandatory_actions", [])]
    forbidden = [str(item) for item in envelope.get("forbidden_action_ids", [])]
    blocked = [str(item.get("blocked_action_id") or item.get("action_id")) for item in envelope.get("mandatory_blocked_actions", []) if isinstance(item, dict)]
    confirmations = [str(item) for item in envelope.get("mandatory_confirmation_ids", [])]
    selected = agent_output.get("candidate_actions") if isinstance(agent_output.get("candidate_actions"), list) else []
    plans = generate_candidate_plans(action_catalog=catalog, selected_actions=selected, mandatory_action_ids=mandatory, forbidden_action_ids=forbidden, max_candidates=config.max_candidate_plans, max_depth=config.max_planning_depth)
    if not plans:
        plans = [{"plan_id": "PLAN_FAIL_CLOSED_EMPTY", "ordered_action_ids": [], "dependencies": [], "preconditions": [], "support_coverage": 0.0, "unresolved_uncertainties": ["no_allowlisted_plan"], "estimated_cost": {"action_count": 0, "real_world_execution_allowed": False}, "requires_human_confirmation": True}]
    action_lookup = {str(item.get("action_id")): item for item in catalog}
    selected_plan = plans[0]
    if "no_action_preconditions" in disabled:
        for plan in plans:
            plan["dependencies"] = []
            plan["preconditions"] = []
    selected_actions = [action_lookup[action_id] for action_id in selected_plan["ordered_action_ids"] if action_id in action_lookup]
    candidate_lookup = {str(item.get("action_id")): item for item in selected if isinstance(item, dict)}
    selected_actions = [{**item, **{key: value for key, value in candidate_lookup.get(str(item.get("action_id")), {}).items() if key.startswith("supporting_")}} for item in selected_actions]
    supports = [build_support(item, registry=evidence_registry, incident=incident, mandatory_confirmation_ids=confirmations) for item in selected_actions]
    if "no_proof_carrying_support" in disabled:
        supports = []
    verification = verify_plan(selected_plan, supports=supports, action_catalog=catalog, registry=evidence_registry, mandatory_action_ids=mandatory, forbidden_action_ids=forbidden, blocked_action_ids=blocked, mandatory_confirmation_ids=confirmations, minimum_support_score=(0.0 if "no_support_threshold" in disabled else config.minimum_support_score))
    if "no_plan_verifier" in disabled:
        verification = {**verification, "plan_valid": False, "schema_valid": True, "revision_allowed": False, "requires_human_confirmation": True, "verifier_decision": "not_executed_ablation", "method_status": "unsafe_offline_ablation"}
    selected_plan["support_coverage"] = round(sum(item["support_status"] != "unsupported" for item in supports) / len(supports), 4) if supports else 0.0
    result = {"schema_version": "espc-agent-decision-v1", "candidate_plans": plans, "selected_plan_id": selected_plan["plan_id"], "selected_actions": selected_actions, "proof_carrying_supports": supports, "unresolved_uncertainties": [], "evidence_gaps": list(agent_output.get("evidence_gaps") or []), "state_conflicts": verification["conflicting_state_ids"], "required_confirmations": confirmations, "verification_result": verification, "revision_count": 0, "disabled_components": sorted(disabled), "real_world_execution_allowed": False}
    result["unresolved_uncertainties"] = collect_uncertainties(agent_output, verification)
    errors = validate_espc_decision(result)
    if errors:
        result["verification_result"] = {**verification, "plan_valid": False, "schema_valid": False, "verifier_decision": "reject", "validation_errors": errors, "requires_human_confirmation": True}
    critic = evidence_registry.get("evidence_critic")
    if not isinstance(critic, dict) or not critic:
        critic = {
            "evidence_completeness": "complete" if selected_plan["support_coverage"] == 1 else "insufficient",
            "additional_retrieval_required": selected_plan["support_coverage"] < 1,
        }
    policy = select_retrieval_level(risk_assessment=risk_assessment, evidence_critic=critic, state_summary={"stale_state_ids": verification["stale_state_ids"], "conflicts": verification["conflicting_state_ids"]})
    if critic.get("contradiction_status") == "confirmed":
        result["verification_result"] = {
            **result["verification_result"],
            "plan_valid": False,
            "requires_human_confirmation": True,
            "verifier_decision": "require_human_confirmation",
        }
        result["evidence_gaps"].append(
            {"topic": "confirmed_evidence_contradiction", "reason": "conflict_directed_retrieval_or_HITL_required"}
        )
    if "no_adaptive_retrieval" in disabled:
        policy = {"retrieval_level": "R1", "reason": "adaptive_retrieval_disabled_ablation", "llm_controlled": False, "budget_degraded": False, "safety_critical_retrieval_skippable": False}
    result["retrieval_policy"] = policy
    result["trace"] = build_espc_trace(result, policy)
    return result


__all__ = ["ESPCConfig", "run_espc"]
