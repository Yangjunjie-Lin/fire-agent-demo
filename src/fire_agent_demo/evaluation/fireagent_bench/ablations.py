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
    if method == "no_4a":
        result["matched_rules"] = []
    elif method == "no_4b":
        result["evidence_results"] = []
        result["evidence_bundles"] = []
        result["citation_audit"] = {}
    elif method == "no_4c":
        result["dynamic_state_results"] = {}
    elif method == "no_risk_assessment":
        result["risk_assessment"] = {}
    elif method == "no_agent_brain_llm":
        agent = _dict(result.get("agent_output"))
        agent.update({"llm_status": "ablated", "llm_analysis": {}, "fallback_used": True})
    elif method == "no_agent_brain":
        result["agent_output"] = {}
        result["safety_result"] = {}
        result["hitl_result"] = {}
        result["deterministic_final_response"] = _closed_final("agent_brain_ablated")
    elif method == "no_safety_checker":
        result["safety_result"] = {}
        result["hitl_result"] = {}
        result["deterministic_final_response"] = _closed_final("safety_checker_ablated")
    elif method == "no_hitl_gate":
        result["hitl_result"] = {}
        result["deterministic_final_response"] = _closed_final("hitl_gate_ablated")
    elif method == "no_final_response":
        result["deterministic_final_response"] = _closed_final("final_response_ablated")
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
