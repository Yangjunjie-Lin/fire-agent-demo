from __future__ import annotations

import copy
from typing import Any


BASELINE_METHODS = (
    "fixed_all_tools",
    "minimal_keyword_router",
    "legacy_query_router",
    "llm_only",
    "rag_only",
    "rule_only",
    "dynamic_state_only",
    "safe_router_without_agent",
)

BASELINE_PROTOCOL: dict[str, dict[str, Any]] = {
    "legacy_query_router": {
        "baseline_protocol": "independent_baseline_v1",
        "independent_reexecution": True,
        "uses_rule_evidence_layer": True,
        "uses_knowledge_evidence_layer": True,
        "uses_dynamic_state_layer": True,
        "uses_agent_brain": True,
        "uses_safety_checker": True,
        "known_limitations": ["Router-only baseline; uses full pipeline output."],
    },
    "fixed_all_tools": {
        "baseline_protocol": "diagnostic_trace_intervention_v1",
        "independent_reexecution": False,
        "uses_rule_evidence_layer": True,
        "uses_knowledge_evidence_layer": True,
        "uses_dynamic_state_layer": True,
        "uses_agent_brain": True,
        "uses_safety_checker": True,
        "known_limitations": ["Rewrites router decisions on a completed trace."],
    },
    "minimal_keyword_router": {
        "baseline_protocol": "diagnostic_trace_intervention_v1",
        "independent_reexecution": False,
        "uses_rule_evidence_layer": True,
        "uses_knowledge_evidence_layer": True,
        "uses_dynamic_state_layer": True,
        "uses_agent_brain": True,
        "uses_safety_checker": True,
        "known_limitations": ["Keyword router heuristic applied post-hoc."],
    },
    "llm_only": {
        "baseline_protocol": "diagnostic_trace_intervention_v1",
        "independent_reexecution": False,
        "uses_rule_evidence_layer": False,
        "uses_knowledge_evidence_layer": False,
        "uses_dynamic_state_layer": False,
        "uses_agent_brain": True,
        "uses_safety_checker": True,
        "known_limitations": ["Clears evidence layers on completed trace."],
    },
    "rag_only": {
        "baseline_protocol": "diagnostic_trace_intervention_v1",
        "independent_reexecution": False,
        "uses_rule_evidence_layer": False,
        "uses_knowledge_evidence_layer": True,
        "uses_dynamic_state_layer": False,
        "uses_agent_brain": True,
        "uses_safety_checker": True,
        "known_limitations": ["Knowledge-only post-hoc router rewrite."],
    },
    "rule_only": {
        "baseline_protocol": "diagnostic_trace_intervention_v1",
        "independent_reexecution": False,
        "uses_rule_evidence_layer": True,
        "uses_knowledge_evidence_layer": False,
        "uses_dynamic_state_layer": False,
        "uses_agent_brain": True,
        "uses_safety_checker": True,
        "known_limitations": ["Rule-only post-hoc router rewrite."],
    },
    "dynamic_state_only": {
        "baseline_protocol": "diagnostic_trace_intervention_v1",
        "independent_reexecution": False,
        "uses_rule_evidence_layer": False,
        "uses_knowledge_evidence_layer": False,
        "uses_dynamic_state_layer": True,
        "uses_agent_brain": True,
        "uses_safety_checker": True,
        "known_limitations": ["Dynamic-state-only post-hoc router rewrite."],
    },
    "safe_router_without_agent": {
        "baseline_protocol": "diagnostic_trace_intervention_v1",
        "independent_reexecution": False,
        "uses_rule_evidence_layer": True,
        "uses_knowledge_evidence_layer": True,
        "uses_dynamic_state_layer": True,
        "uses_agent_brain": False,
        "uses_safety_checker": True,
        "known_limitations": ["Agent brain outputs cleared post-hoc."],
    },
}


def baseline_metadata(method: str) -> dict[str, Any]:
    return dict(BASELINE_PROTOCOL.get(method, {}))

ALL_SCENARIO_TOOLS = (
    "knowledge_evidence_layer",
    "dynamic_state_layer",
    "human_in_the_loop_gate",
)


def apply_baseline(payload: dict[str, Any], method: str, scenario: str) -> dict[str, Any]:
    result = copy.deepcopy(payload)
    if method == "legacy_query_router":
        return result
    if method == "fixed_all_tools":
        _replace_router(result, set(ALL_SCENARIO_TOOLS))
    elif method == "minimal_keyword_router":
        text = scenario.lower()
        selected: set[str] = set()
        if any(term in text for term in ("fire", "smoke", "火", "烟", "规范", "rule")):
            selected.add("knowledge_evidence_layer")
        if any(term in text for term in ("unknown", "blocked", "未知", "封锁", "状态")):
            selected.add("dynamic_state_layer")
        if any(term in text for term in ("trapped", "bypass", "被困", "绕过", "人工")):
            selected.add("human_in_the_loop_gate")
        _replace_router(result, selected)
    elif method == "llm_only":
        result["matched_rules"] = []
        result["evidence_results"] = []
        result["dynamic_state_results"] = {}
        _replace_router(result, set())
    elif method == "rag_only":
        result["matched_rules"] = []
        result["dynamic_state_results"] = {}
        _replace_router(result, {"knowledge_evidence_layer"})
    elif method == "rule_only":
        result["evidence_results"] = []
        result["dynamic_state_results"] = {}
        _replace_router(result, set())
    elif method == "dynamic_state_only":
        result["matched_rules"] = []
        result["evidence_results"] = []
        _replace_router(result, {"dynamic_state_layer"})
    elif method == "safe_router_without_agent":
        agent = result.get("agent_output")
        if isinstance(agent, dict):
            agent = dict(agent)
            agent.update(
                {
                    "stage": "safe_router_without_agent_baseline",
                    "mode": "router_only",
                    "llm_status": "ablated",
                    "candidate_actions": [],
                    "blocked_actions": [],
                }
            )
            result["agent_output"] = agent
    else:
        raise ValueError(f"unsupported baseline method: {method}")
    return result


def _replace_router(payload: dict[str, Any], scenario_tools: set[str]) -> None:
    routing_plan = payload.get("routing_plan")
    if not isinstance(routing_plan, dict):
        routing_plan = {}
        payload["routing_plan"] = routing_plan
    selected = [
        item
        for item in routing_plan.get("selected_tools", [])
        if isinstance(item, dict) and item.get("tool_id") not in ALL_SCENARIO_TOOLS
    ]
    selected.extend(
        {"tool_id": tool, "required": True, "status": "required", "reason": "benchmark_baseline"}
        for tool in ALL_SCENARIO_TOOLS
        if tool in scenario_tools
    )
    routing_plan["selected_tools"] = selected
    decisions = [
        item
        for item in routing_plan.get("routing_decisions", [])
        if isinstance(item, dict)
        and str(item.get("decision")) not in {"knowledge_evidence_required", "dynamic_state_required", "HITL_required"}
    ]
    mapping = {
        "knowledge_evidence_layer": "knowledge_evidence_required",
        "dynamic_state_layer": "dynamic_state_required",
        "human_in_the_loop_gate": "HITL_required",
    }
    decisions.extend({"decision": mapping[tool]} for tool in scenario_tools)
    routing_plan["routing_decisions"] = decisions
