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
    if method == "no_4a":
        result["matched_rules"] = []
        _strip_supports(result, "supporting_rule_ids")
        _append_gap(result, "intervention", "4A_rule_filter", "4A_rule_filter_removed")
    elif method == "no_4b":
        result["evidence_results"] = []
        result["evidence_bundles"] = []
        result["citation_audit"] = {}
        _strip_supports(result, "supporting_evidence_chunk_ids")
        final = _dict(result.get("deterministic_final_response"))
        final["citations"] = []
        result["deterministic_final_response"] = final
        _append_gap(
            result,
            "intervention",
            "4B_evidence_grounding",
            "4B_evidence_grounding_removed",
        )
    elif method == "no_4c":
        result["dynamic_state_results"] = {}
        _strip_supports(result, "supporting_state_ids")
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
            agent["missing_confirmations"] = existing
            result["agent_output"] = agent
            supervisor = _dict(result.get("supervisor_plan"))
            degraded = _dict(supervisor.get("degraded_mode"))
            degraded["status"] = "degraded"
            supervisor["degraded_mode"] = degraded
            result["supervisor_plan"] = supervisor
            _append_gap(result, "degraded", "4C_dynamic_state_tools", "dynamic_state_gap")
        _append_gap(
            result,
            "intervention",
            "4C_dynamic_state_tools",
            "4C_dynamic_state_removed",
        )
    elif method == "no_risk_assessment":
        result["risk_assessment"] = {}
        agent = _dict(result.get("agent_output"))
        agent["risk_level"] = "unknown"
        agent["all_risk_signals"] = []
        agent["risk_assessment"] = {}
        result["agent_output"] = agent
        _append_gap(
            result, "intervention", "risk_assessment", "risk_assessment_removed"
        )
    elif method == "no_agent_brain_llm":
        agent = _dict(result.get("agent_output"))
        agent.update(
            {
                "llm_status": "ablated",
                "llm_analysis": {},
                "fallback_used": True,
                "llm_usage": {},
            }
        )
        result["agent_output"] = agent
        _append_gap(
            result,
            "intervention",
            "llm_primary_agent_brain",
            "agent_brain_llm_removed",
        )
    elif method == "no_agent_brain":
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
        _append_gap(
            result, "intervention", "safety_checker", "safety_checker_removed"
        )
    elif method == "no_hitl_gate":
        result["hitl_result"] = {"hitl_required": False, "status": "unavailable"}
        result["deterministic_final_response"] = _closed_final("hitl_gate_ablated")
        _append_gap(
            result, "intervention", "human_in_the_loop_gate", "hitl_gate_removed"
        )
    elif method == "no_final_response":
        result["deterministic_final_response"] = _closed_final("final_response_ablated")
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


def _strip_supports(result: dict[str, Any], field: str) -> None:
    for section in ("agent_output", "safety_result"):
        container = _dict(result.get(section))
        for key in ("candidate_actions", "blocked_actions", "blocked_actions_enforced"):
            actions = _list(container.get(key))
            for action in actions:
                if isinstance(action, dict):
                    action[field] = []
        result[section] = container


def _dynamic_state_required(payload: dict[str, Any]) -> bool:
    supervisor = _dict(payload.get("supervisor_plan"))
    evidence_req = _dict(supervisor.get("evidence_requirements"))
    required_state_types = _list(evidence_req.get("required_state_types"))
    routing = _list(supervisor.get("routing_decisions"))
    if required_state_types:
        return True
    for item in routing:
        decision = str(_dict(item).get("decision") if isinstance(item, dict) else item)
        if decision == "4C_required":
            return True
    return False
