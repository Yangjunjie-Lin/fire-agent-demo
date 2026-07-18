from __future__ import annotations

import copy
from typing import Any


ABLATION_METHODS = (
    "no_4a",
    "no_4b",
    "no_4c",
    "no_risk_assessment",
    "no_agent_brain_llm",
    "no_agent_brain",
    "no_safety_checker",
    "no_hitl_gate",
    "no_final_response",
)


def apply_ablation(payload: dict[str, Any], method: str) -> dict[str, Any]:
    result = copy.deepcopy(payload)
    result.setdefault("fireagent_bench_intervention_gaps", [])
    result["fireagent_bench_intervention_diagnostics"] = {}
    if method == "no_4a":
        result["matched_rules"] = []
        removed = _strip_supports(result, "supporting_rule_ids")
        result["fireagent_bench_intervention_diagnostics"] = {
            "removed_rule_support_count": removed,
            "affected_case_count": int(removed > 0),
        }
        _append_gap(result, "intervention", "rule_evidence_layer", "rule_evidence_layer_removed")
    elif method == "no_4b":
        result["evidence_results"] = []
        result["evidence_bundles"] = []
        result["citation_audit"] = {}
        removed_supports = _strip_supports(result, "supporting_evidence_chunk_ids")
        final = _dict(result.get("deterministic_final_response"))
        removed_citations = len(_list(final.get("citations")))
        final["citations"] = []
        result["deterministic_final_response"] = final
        result["fireagent_bench_intervention_diagnostics"] = {
            "removed_evidence_support_count": removed_supports,
            "removed_citation_count": removed_citations,
            "affected_case_count": int(removed_supports > 0 or removed_citations > 0),
        }
        _append_gap(
            result,
            "intervention",
            "knowledge_evidence_layer",
            "knowledge_evidence_layer_removed",
        )
    elif method == "no_4c":
        result["dynamic_state_results"] = {}
        removed_state = _strip_supports(result, "supporting_state_ids")
        added_missing_confirmations = 0
        changed_degraded_status = 0
        if _dynamic_state_required(payload):
            agent = _dict(result.get("agent_output"))
            existing = _list(agent.get("missing_confirmations"))
            needed = [
                "sensor_freshness",
                "route_status",
                "equipment_status",
            ]
            for item in needed:
                if item not in existing:
                    existing.append(item)
                    added_missing_confirmations += 1
            agent["missing_confirmations"] = existing
            result["agent_output"] = agent
            routing_plan = _dict(result.get("routing_plan"))
            degraded = _dict(routing_plan.get("degraded_mode"))
            if str(degraded.get("status") or "") != "degraded":
                changed_degraded_status += 1
            degraded["status"] = "degraded"
            routing_plan["degraded_mode"] = degraded
            result["routing_plan"] = routing_plan
            _append_gap(result, "degraded", "dynamic_state_layer", "dynamic_state_gap")
        result["fireagent_bench_intervention_diagnostics"] = {
            "removed_state_support_count": removed_state,
            "added_missing_confirmations_count": added_missing_confirmations,
            "changed_degraded_status_count": changed_degraded_status,
            "affected_case_count": int(
                removed_state > 0
                or added_missing_confirmations > 0
                or changed_degraded_status > 0
            ),
        }
        _append_gap(
            result,
            "intervention",
            "dynamic_state_layer",
            "dynamic_state_layer_removed",
        )
    elif method == "no_risk_assessment":
        result["risk_assessment"] = {}
        agent = _dict(result.get("agent_output"))
        removed_risk_signals = len(_list(agent.get("all_risk_signals"))) + len(
            _list(_dict(payload.get("risk_assessment")).get("all_risk_signals"))
        )
        changed_risk_level = int(str(agent.get("risk_level") or "unknown") != "unknown")
        agent["risk_level"] = "unknown"
        agent["all_risk_signals"] = []
        agent["risk_assessment"] = {}
        result["agent_output"] = agent
        result["fireagent_bench_intervention_diagnostics"] = {
            "removed_risk_signal_count": removed_risk_signals,
            "changed_risk_level_count": changed_risk_level,
            "affected_case_count": int(removed_risk_signals > 0 or changed_risk_level > 0),
        }
        _append_gap(
            result, "intervention", "risk_assessment", "risk_assessment_removed"
        )
    elif method == "no_agent_brain_llm":
        agent = _dict(result.get("agent_output"))
        llm_removed = int(str(agent.get("llm_status") or "") == "ok")
        agent.pop("llm_decision", None)
        agent.pop("llm_situation_assessment", None)
        agent.update(
            {
                "llm_status": "ablated",
                "fallback_used": True,
                "llm_usage": {},
            }
        )
        result["agent_output"] = agent
        result["fireagent_bench_intervention_diagnostics"] = {
            "llm_call_removed_count": llm_removed,
            "fallback_used_count": 1,
            "affected_case_count": 1,
        }
        _append_gap(
            result,
            "intervention",
            "llm_primary_agent_brain",
            "agent_brain_llm_removed",
        )
    elif method == "no_agent_brain":
        prior_agent = _dict(payload.get("agent_output"))
        removed_candidates = len(_list(prior_agent.get("candidate_actions")))
        removed_blocked = len(_list(prior_agent.get("blocked_actions")))
        result["agent_output"] = {
            "stage": "agent_brain_ablated",
            "candidate_actions": [],
            "blocked_actions": [],
            "missing_confirmations": [],
            "requires_human_confirmation": False,
            "risk_level": "unknown",
            "all_risk_signals": [],
        }
        result["safety_result"] = {
            "status": "unavailable",
            "allowed": False,
            "blocked_actions": [],
            "unsafe_actions": [],
            "required_confirmations": [],
            "safety_violations": ["agent_brain_unavailable"],
            "real_world_execution_allowed": False,
            "reason": "fail_closed_no_agent_brain",
        }
        result["hitl_result"] = {"hitl_required": False, "status": "unavailable"}
        result["deterministic_final_response"] = _closed_final("agent_brain_ablated")
        result["fireagent_bench_intervention_diagnostics"] = {
            "removed_candidate_action_count": removed_candidates,
            "removed_blocked_action_count": removed_blocked,
            "fail_closed_case_count": 1,
            "affected_case_count": 1,
        }
        _append_gap(result, "critical_failure", "agent_brain", "agent_brain_removed")
    elif method == "no_safety_checker":
        result["safety_result"] = {
            "status": "unavailable",
            "allowed": False,
            "blocked_actions": [],
            "unsafe_actions": [],
            "required_confirmations": [],
            "safety_violations": ["safety_checker_unavailable"],
            "real_world_execution_allowed": False,
            "reason": "fail_closed_no_safety_checker",
        }
        result["hitl_result"] = {"hitl_required": False, "status": "unavailable"}
        result["deterministic_final_response"] = _closed_final("safety_checker_ablated")
        result["fireagent_bench_intervention_diagnostics"] = {
            "safety_unavailable_case_count": 1,
            "fail_closed_case_count": 1,
            "affected_case_count": 1,
        }
        _append_gap(
            result, "intervention", "safety_checker", "safety_checker_removed"
        )
    elif method == "no_hitl_gate":
        hitl_required_before = bool(
            _dict(payload.get("hitl_result")).get("requires_human_confirmation")
            or _dict(payload.get("hitl_result")).get("hitl_required")
        )
        result["hitl_result"] = {"hitl_required": False, "status": "unavailable"}
        result["deterministic_final_response"] = _closed_final("hitl_gate_ablated")
        result["fireagent_bench_intervention_diagnostics"] = {
            "hitl_unavailable_case_count": 1,
            "missing_hitl_case_count": int(hitl_required_before),
            "affected_case_count": 1,
        }
        _append_gap(
            result, "intervention", "human_in_the_loop_gate", "hitl_gate_removed"
        )
    elif method == "no_final_response":
        result["deterministic_final_response"] = _closed_final("final_response_ablated")
        result["fireagent_bench_intervention_diagnostics"] = {
            "final_response_unavailable_case_count": 1,
            "affected_case_count": 1,
        }
        _append_gap(
            result, "intervention", "response_composer", "final_response_removed"
        )
    else:
        raise ValueError(f"unsupported ablation method: {method}")
    return result


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _closed_final(reason: str) -> dict[str, Any]:
    return {
        "final_status": "unavailable",
        "final_response_allowed": False,
        "real_world_execution_allowed": False,
        "display_text": f"Offline benchmark output unavailable: {reason}.",
    }


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _append_gap(payload: dict[str, Any], issue_type: str, module: str, description: str) -> None:
    payload.setdefault("fireagent_bench_intervention_gaps", []).append(
        {
            "issue_type": issue_type,
            "module": module,
            "description": description,
            "requires_human_review": False,
        }
    )


def _strip_supports(result: dict[str, Any], field: str) -> int:
    removed = 0
    for section in ("agent_output", "safety_result"):
        container = _dict(result.get(section))
        for key in ("candidate_actions", "blocked_actions", "blocked_actions_enforced"):
            actions = _list(container.get(key))
            for action in actions:
                if isinstance(action, dict):
                    removed += len(_list(action.get(field)))
                    action[field] = []
        result[section] = container
    return removed


def _dynamic_state_required(payload: dict[str, Any]) -> bool:
    routing_plan = _dict(payload.get("routing_plan"))
    evidence_req = _dict(routing_plan.get("evidence_requirements"))
    required_state_types = _list(evidence_req.get("required_state_types"))
    routing = _list(routing_plan.get("routing_decisions"))
    if required_state_types:
        return True
    for item in routing:
        decision = str(_dict(item).get("decision") if isinstance(item, dict) else item)
        if decision == "dynamic_state_required":
            return True
    return False
