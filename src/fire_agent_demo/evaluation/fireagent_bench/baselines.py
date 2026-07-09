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
)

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
    else:
        raise ValueError(f"unsupported baseline method: {method}")
    return result


def _replace_router(payload: dict[str, Any], scenario_tools: set[str]) -> None:
    supervisor = payload.get("supervisor_plan")
    if not isinstance(supervisor, dict):
        supervisor = {}
        payload["supervisor_plan"] = supervisor
    selected = [
        item
        for item in supervisor.get("selected_tools", [])
        if isinstance(item, dict) and item.get("tool_id") not in ALL_SCENARIO_TOOLS
    ]
    selected.extend(
        {"tool_id": tool, "required": True, "status": "required", "reason": "benchmark_baseline"}
        for tool in ALL_SCENARIO_TOOLS
        if tool in scenario_tools
    )
    supervisor["selected_tools"] = selected
    decisions = [
        item
        for item in supervisor.get("routing_decisions", [])
        if isinstance(item, dict)
        and str(item.get("decision")) not in {"knowledge_evidence_required", "dynamic_state_required", "HITL_required"}
    ]
    mapping = {
        "knowledge_evidence_layer": "knowledge_evidence_required",
        "dynamic_state_layer": "dynamic_state_required",
        "human_in_the_loop_gate": "HITL_required",
    }
    decisions.extend({"decision": mapping[tool]} for tool in scenario_tools)
    supervisor["routing_decisions"] = decisions
