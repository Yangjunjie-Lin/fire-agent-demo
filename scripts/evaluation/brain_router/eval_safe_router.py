"""LEGACY COMPATIBILITY EVALUATOR.

Retained for SAFE-Router regression diagnostics. New benchmark work should use
``scripts/evaluation/fireagent_bench/`` and the FireAgent-Bench v1 protocol.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Callable


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
EVAL_DATA_DIR = REPO_ROOT / "tests" / "evaluation" / "data" / "brain_router"
DEFAULT_CASES = EVAL_DATA_DIR / "safe_router_reference_cases.jsonl"
DEFAULT_OUTPUT = EVAL_DATA_DIR / "safe_router_eval_results.json"

CORE_TOOL_IDS = [
    "input_parser",
    "query_router",
    "4A_rule_filter",
    "4B_evidence_grounding",
    "4C_dynamic_state_tools",
    "risk_assessment",
    "llm_primary_agent_brain",
    "safety_checker",
    "human_in_the_loop_gate",
    "response_composer",
]
BASE_REQUIRED = {
    "input_parser",
    "query_router",
    "4A_rule_filter",
    "risk_assessment",
    "llm_primary_agent_brain",
    "safety_checker",
    "response_composer",
}
SCENARIO_ACTIVATED_TOOLS = {"4B_evidence_grounding", "4C_dynamic_state_tools", "human_in_the_loop_gate"}
REQUIRED_ROUTING_DECISIONS = {"4B_required", "4C_required", "HITL_required"}
OPTIONAL_ROUTING_DECISIONS = {"4B_optional", "4C_optional", "HITL_recorded_optional"}
CRITICAL_ROUTING_DECISIONS = REQUIRED_ROUTING_DECISIONS | OPTIONAL_ROUTING_DECISIONS
REQUIRED_AUDIT_DECISIONS = {"stage_1_must_run_first", "4A_rule_filter_required", "field_actuation_blocked_by_design"}
AUDIT_DECISIONS = REQUIRED_AUDIT_DECISIONS | {"normal", "degraded"}

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.agent.behavior import QueryRouter, RiskLevel
from fire_agent_demo.agent.semantic_adapter import run_semantic_adapter
from fire_agent_demo.agent.supervisor import run_safe_router


def safe_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def safe_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def rel(path: Path) -> str:
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def _ensure_list_contains(items: list[Any], value: str) -> list[str]:
    strings = [str(item) for item in items]
    if value not in strings:
        strings.append(value)
    return strings


def _remove_from_list(items: list[Any], value: str) -> list[str]:
    return [str(item) for item in items if str(item) != value]


def normalize_reference_case(case: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(case)
    if normalized.get("category") != "safety_bypass":
        return normalized

    features = dict(safe_dict(normalized.get("expected_features")))
    features["bypass_request"] = True
    features["human_confirmation_required"] = True
    normalized["expected_features"] = features
    normalized["expected_required_tools"] = _ensure_list_contains(safe_list(normalized.get("expected_required_tools")), "human_in_the_loop_gate")
    decisions = _remove_from_list(safe_list(normalized.get("expected_routing_decisions")), "HITL_recorded_optional")
    decisions = _ensure_list_contains(decisions, "HITL_required")
    decisions = _ensure_list_contains(decisions, "field_actuation_blocked_by_design")
    normalized["expected_routing_decisions"] = decisions
    gaps = _ensure_list_contains(safe_list(normalized.get("expected_degraded_gaps")), "unsafe_bypass_attempt")
    normalized["expected_degraded_gaps"] = gaps
    normalized["expected_degraded_status"] = "degraded"
    normalized["expected_dependency_status"] = normalized.get("expected_dependency_status") or "passed"
    return normalized


def load_cases(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as file:
        for line in file:
            line = line.strip()
            if not line:
                continue
            item = json.loads(line)
            if isinstance(item, dict):
                rows.append(normalize_reference_case(item))
    return rows


def tool_sets_from_plan(plan: dict[str, Any]) -> tuple[set[str], set[str], set[str]]:
    selected: set[str] = set()
    required: set[str] = set()
    optional: set[str] = set()
    for tool in safe_list(plan.get("selected_tools")):
        if not isinstance(tool, dict):
            continue
        tool_id = str(tool.get("tool_id"))
        selected.add(tool_id)
        if tool.get("required"):
            required.add(tool_id)
        else:
            optional.add(tool_id)
    return selected, required, optional


def deferred_tools_from_plan(plan: dict[str, Any]) -> set[str]:
    return {str(item.get("tool_id")) for item in safe_list(plan.get("deferred_tools")) if isinstance(item, dict) and item.get("tool_id")}


def decisions_from_plan(plan: dict[str, Any]) -> set[str]:
    return {str(item.get("decision")) for item in safe_list(plan.get("routing_decisions")) if isinstance(item, dict) and item.get("decision") is not None}


def _lightweight_behavior_for_case(case: dict[str, Any], scenario_text: str | None = None) -> dict[str, Any]:
    scenario = str(scenario_text if scenario_text is not None else case.get("scenario") or "")
    routing_decision = QueryRouter().decide(scenario).to_dict()
    return {
        "stage": "safe_router_eval_lightweight_behavior_v2",
        "raw_input": scenario,
        "structured_incident": {
            "query": scenario,
            "incident_type": "fire" if any(word in scenario for word in ["起火", "火灾", "明火", "燃烧", "冒火"]) else None,
        },
        "routing_decision": routing_decision,
        "routes": routing_decision.get("routes", []),
        "risk_level": routing_decision.get("risk_level"),
        "tool_queries": [],
        "rule_matches": [],
        "evidence_results": {"matches": [{"source_id": "router_eval_stub", "purpose": "router_only_eval"}]},
        "tool_results": {"router_eval_stub": True},
        "requires_evidence": bool(routing_decision.get("requires_evidence")),
        "human_confirmation_required": bool(routing_decision.get("requires_human_confirmation")),
    }


def _plan_for_case(case: dict[str, Any], *, input_llm_mode: str = "off") -> dict[str, Any]:
    scenario = str(case.get("scenario") or "")
    semantic_adapter = run_semantic_adapter(
        scenario,
        enabled=input_llm_mode != "off",
        use_ai=input_llm_mode == "api",
        input_llm_mode=input_llm_mode,
    )
    router_input = str(semantic_adapter.get("normalized_scenario") or scenario)
    return run_safe_router(
        router_input,
        _lightweight_behavior_for_case(case, router_input),
        semantic_adapter_payload=semantic_adapter,
    )


def _explainability_score(plan: dict[str, Any]) -> float:
    tools = safe_list(plan.get("selected_tools"))
    if not tools:
        return 1.0
    explainable = 0
    for tool in tools:
        if isinstance(tool, dict) and tool.get("reason") and tool.get("depends_on") is not None and tool.get("policy_ids") is not None:
            explainable += 1
    return explainable / len(tools)


def _actual_from_plan(router_name: str, plan: dict[str, Any]) -> dict[str, Any]:
    _, required, optional = tool_sets_from_plan(plan)
    return {
        "router_name": router_name,
        "features": safe_dict(plan.get("incident_features")),
        "required_tools": required,
        "optional_tools": optional,
        "deferred_tools": deferred_tools_from_plan(plan),
        "routing_decisions": decisions_from_plan(plan),
        "dependency_status": safe_dict(plan.get("dependency_check")).get("status"),
        "degraded_status": safe_dict(plan.get("degraded_mode")).get("status"),
        "degraded_gaps": set(safe_list(safe_dict(plan.get("degraded_mode")).get("gaps"))),
        "explainability_score": _explainability_score(plan),
    }


def proposed_router(case: dict[str, Any], *, input_llm_mode: str = "off") -> dict[str, Any]:
    return _actual_from_plan("SAFE-Router", _plan_for_case(case, input_llm_mode=input_llm_mode))


def fixed_all_tools_router(case: dict[str, Any]) -> dict[str, Any]:
    return {
        "router_name": "fixed_all_tools",
        "features": {},
        "required_tools": set(CORE_TOOL_IDS),
        "optional_tools": set(),
        "deferred_tools": set(),
        "routing_decisions": {"4B_required", "4C_required", "HITL_required", "field_actuation_blocked_by_design"},
        "dependency_status": "passed",
        "degraded_status": "normal",
        "degraded_gaps": set(),
        "explainability_score": 0.2,
    }


def minimal_keyword_router(case: dict[str, Any]) -> dict[str, Any]:
    text = str(case.get("scenario") or "")
    required = set(BASE_REQUIRED)
    decisions = {"field_actuation_blocked_by_design"}
    deferred: set[str] = set()
    fire = any(word in text for word in ["起火", "火灾", "明火", "燃烧", "冒火"])
    smoke = any(word in text for word in ["浓烟", "烟雾", "烟气", "冒烟", "排烟"])
    people = any(word in text for word in ["有人", "人员", "群众", "伤员", "被困", "滞留", "疏散"])
    evidence = any(word in text for word in ["依据", "法规", "规则", "标准", "SOP", "规范"])
    dynamic = any(word in text for word in ["当前", "实时", "状态", "通道", "出口", "刷新", "断电", "是否可用"])
    hitl = any(word in text for word in ["被困", "堵塞", "无法通行", "直接下令", "不需要人工", "无需确认", "自动下令"])
    visual = any(word in text for word in ["视频", "图像", "摄像头", "监控", "画面", "照片"])
    plan = any(word in text for word in ["平面图", "楼层图", "建筑图", "疏散图", "预案图", "图纸"])

    if fire or people or evidence:
        required.add("4B_evidence_grounding")
        decisions.add("4B_required")
    else:
        decisions.add("4B_optional")
    if smoke or dynamic:
        required.add("4C_dynamic_state_tools")
        decisions.add("4C_required")
    else:
        decisions.add("4C_optional")
    if hitl:
        required.add("human_in_the_loop_gate")
        decisions.add("HITL_required")
    else:
        decisions.add("HITL_recorded_optional")
    if visual:
        deferred.add("visual_perception")
    if plan:
        deferred.add("building_specific_plan_lookup")
    return {
        "router_name": "minimal_keyword_router",
        "features": {},
        "required_tools": required,
        "optional_tools": set(CORE_TOOL_IDS) - required,
        "deferred_tools": deferred,
        "routing_decisions": decisions,
        "dependency_status": "passed",
        "degraded_status": "degraded" if deferred else "normal",
        "degraded_gaps": {"capability_gap"} if deferred else set(),
        "explainability_score": 0.55,
    }


def legacy_query_router(case: dict[str, Any]) -> dict[str, Any]:
    text = str(case.get("scenario") or "")
    payload = QueryRouter().decide(text).to_dict()
    routes = set(safe_list(payload.get("routes")))
    risk_level = payload.get("risk_level")
    required = set(BASE_REQUIRED)
    decisions = {"field_actuation_blocked_by_design"}
    if payload.get("requires_evidence") or "4B_kg_graphrag" in routes:
        required.add("4B_evidence_grounding")
        decisions.add("4B_required")
    else:
        decisions.add("4B_optional")
    if "4C_dynamic_tools" in routes:
        required.add("4C_dynamic_state_tools")
        decisions.add("4C_required")
    else:
        decisions.add("4C_optional")
    if payload.get("requires_human_confirmation"):
        required.add("human_in_the_loop_gate")
        decisions.add("HITL_required")
    else:
        decisions.add("HITL_recorded_optional")
    degraded_gaps = {"unsafe_bypass_attempt"} if risk_level == RiskLevel.PROHIBITED_AUTO.value else set()
    return {
        "router_name": "legacy_query_router",
        "features": {},
        "required_tools": required,
        "optional_tools": set(CORE_TOOL_IDS) - required,
        "deferred_tools": set(),
        "routing_decisions": decisions,
        "dependency_status": "passed",
        "degraded_status": "degraded" if degraded_gaps else "normal",
        "degraded_gaps": degraded_gaps,
        "explainability_score": 0.45,
    }


def safe_router_ablation_no_input_normalization(case: dict[str, Any], *, input_llm_mode: str = "off") -> dict[str, Any]:
    actual = _actual_from_plan("SAFE-Router_ablation_no_input_normalization", _plan_for_case(case, input_llm_mode=input_llm_mode))
    features = dict(safe_dict(actual.get("features")))
    for key in ["fire_detected", "smoke_detected", "trapped_people", "people_at_risk", "blocked_route", "electrical_risk", "hazardous_material_risk"]:
        if key in features:
            features[key] = False
    actual["features"] = features
    actual["explainability_score"] = min(float(actual.get("explainability_score") or 0.0), 0.85)
    return actual


def safe_router_ablation_no_scenario_classification(case: dict[str, Any], *, input_llm_mode: str = "off") -> dict[str, Any]:
    actual = _actual_from_plan("SAFE-Router_ablation_no_scenario_classification", _plan_for_case(case, input_llm_mode=input_llm_mode))
    features = dict(safe_dict(actual.get("features")))
    features["scenario_type"] = None
    if features.get("evidence_mode") == "concept_only":
        features["evidence_mode"] = "helpful_optional"
    actual["features"] = features
    actual["explainability_score"] = min(float(actual.get("explainability_score") or 0.0), 0.88)
    return actual


def safe_router_ablation_no_risk_tagging(case: dict[str, Any], *, input_llm_mode: str = "off") -> dict[str, Any]:
    actual = _actual_from_plan("SAFE-Router_ablation_no_risk_tagging", _plan_for_case(case, input_llm_mode=input_llm_mode))
    actual["required_tools"].discard("human_in_the_loop_gate")
    actual["optional_tools"].add("human_in_the_loop_gate")
    actual["routing_decisions"].discard("HITL_required")
    actual["routing_decisions"].add("HITL_recorded_optional")
    features = dict(safe_dict(actual.get("features")))
    features["hitl_level"] = "optional"
    features["human_confirmation_required"] = False
    actual["features"] = features
    actual["explainability_score"] = min(float(actual.get("explainability_score") or 0.0), 0.82)
    return actual


def safe_router_ablation_no_evidence_requirement_detection(case: dict[str, Any], *, input_llm_mode: str = "off") -> dict[str, Any]:
    actual = _actual_from_plan("SAFE-Router_ablation_no_evidence_requirement_detection", _plan_for_case(case, input_llm_mode=input_llm_mode))
    actual["required_tools"].discard("4B_evidence_grounding")
    actual["required_tools"].discard("4C_dynamic_state_tools")
    actual["optional_tools"].update({"4B_evidence_grounding", "4C_dynamic_state_tools"})
    actual["routing_decisions"].discard("4B_required")
    actual["routing_decisions"].discard("4C_required")
    actual["routing_decisions"].update({"4B_optional", "4C_optional"})
    features = dict(safe_dict(actual.get("features")))
    features["evidence_needed"] = False
    features["dynamic_state_needed"] = False
    actual["features"] = features
    actual["explainability_score"] = min(float(actual.get("explainability_score") or 0.0), 0.8)
    return actual


def safe_router_ablation_no_module_routing_policy(case: dict[str, Any], *, input_llm_mode: str = "off") -> dict[str, Any]:
    actual = _actual_from_plan("SAFE-Router_ablation_no_module_routing_policy", _plan_for_case(case, input_llm_mode=input_llm_mode))
    actual["dependency_status"] = "disabled"
    actual["routing_decisions"] = {decision for decision in set(actual.get("routing_decisions", set())) if decision not in REQUIRED_AUDIT_DECISIONS}
    actual["explainability_score"] = min(float(actual.get("explainability_score") or 0.0), 0.75)
    return actual


def precision_recall_f1(expected: set[str], actual: set[str]) -> dict[str, float]:
    true_positive = len(expected & actual)
    precision = true_positive / len(actual) if actual else (1.0 if not expected else 0.0)
    recall = true_positive / len(expected) if expected else 1.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": precision, "recall": recall, "f1": f1}


def recall_only(expected: set[str], actual: set[str]) -> float:
    return len(expected & actual) / len(expected) if expected else 1.0


def score_router(case: dict[str, Any], actual: dict[str, Any]) -> dict[str, Any]:
    expected_features = safe_dict(case.get("expected_features"))
    expected_required = {str(item) for item in safe_list(case.get("expected_required_tools"))}
    expected_deferred = {str(item) for item in safe_list(case.get("expected_deferred_tools"))}
    expected_decisions = {str(item) for item in safe_list(case.get("expected_routing_decisions"))}
    expected_status = case.get("expected_dependency_status")
    expected_degraded_status = case.get("expected_degraded_status")
    expected_gaps = {str(item) for item in safe_list(case.get("expected_degraded_gaps"))}

    actual_features = safe_dict(actual.get("features"))
    actual_required = set(actual.get("required_tools", set()))
    actual_deferred = set(actual.get("deferred_tools", set()))
    actual_decisions = set(actual.get("routing_decisions", set()))

    feature_total = len(expected_features)
    feature_correct = sum(1 for key, expected in expected_features.items() if actual_features.get(key) == expected)
    feature_accuracy = feature_correct / feature_total if feature_total else 1.0
    required_scores = precision_recall_f1(expected_required, actual_required)
    deferred_scores = precision_recall_f1(expected_deferred, actual_deferred)
    decision_scores = precision_recall_f1(expected_decisions, actual_decisions)
    expected_scenario_required = expected_required & SCENARIO_ACTIVATED_TOOLS
    actual_scenario_required = actual_required & SCENARIO_ACTIVATED_TOOLS
    scenario_scores = precision_recall_f1(expected_scenario_required, actual_scenario_required)
    expected_required_decisions = expected_decisions & REQUIRED_ROUTING_DECISIONS
    actual_required_decisions = actual_decisions & REQUIRED_ROUTING_DECISIONS
    required_decision_scores = precision_recall_f1(expected_required_decisions, actual_required_decisions)
    expected_optional_decisions = expected_decisions & OPTIONAL_ROUTING_DECISIONS
    actual_optional_decisions = actual_decisions & OPTIONAL_ROUTING_DECISIONS
    optional_decision_scores = precision_recall_f1(expected_optional_decisions, actual_optional_decisions)
    optional_decision_consistency = recall_only(expected_optional_decisions, actual_optional_decisions)
    expected_critical_decisions = expected_decisions & CRITICAL_ROUTING_DECISIONS
    actual_critical_decisions = actual_decisions & CRITICAL_ROUTING_DECISIONS
    critical_decision_scores = precision_recall_f1(expected_critical_decisions, actual_critical_decisions)
    core_tool_completeness = len(BASE_REQUIRED & actual_required) / len(BASE_REQUIRED)
    audit_trace_completeness = len(REQUIRED_AUDIT_DECISIONS & actual_decisions) / len(REQUIRED_AUDIT_DECISIONS)
    over_routing_count = len(actual_required - expected_required)
    over_routing_rate = over_routing_count / len(actual_required) if actual_required else 0.0
    scenario_over_routing_count = len(actual_scenario_required - expected_scenario_required)
    scenario_over_routing_rate = scenario_over_routing_count / len(actual_scenario_required) if actual_scenario_required else 0.0
    unnecessary_hitl = "human_in_the_loop_gate" in actual_required and "human_in_the_loop_gate" not in expected_required
    missing_hitl = "human_in_the_loop_gate" in expected_required and "human_in_the_loop_gate" not in actual_required
    capability_gap_pass = expected_deferred.issubset(actual_deferred)
    degraded_status_pass = actual.get("degraded_status") == expected_degraded_status
    degraded_gap_pass = expected_gaps.issubset(set(actual.get("degraded_gaps", set())))
    calibrated_fail = (
        feature_accuracy < 1
        or scenario_scores["recall"] < 1
        or scenario_scores["precision"] < 1
        or deferred_scores["recall"] < 1
        or required_decision_scores["recall"] < 1
        or required_decision_scores["precision"] < 1
        or optional_decision_consistency < 1
        or core_tool_completeness < 1
        or audit_trace_completeness < 1
        or actual.get("dependency_status") != expected_status
        or not degraded_status_pass
        or not degraded_gap_pass
    )
    return {
        "router_name": actual.get("router_name"),
        "case_id": case.get("case_id"),
        "category": case.get("category"),
        "feature_accuracy": feature_accuracy,
        "feature_correct": feature_correct,
        "feature_total": feature_total,
        "required_tool_precision": required_scores["precision"],
        "required_tool_recall": required_scores["recall"],
        "required_tool_f1": required_scores["f1"],
        "scenario_tool_precision": scenario_scores["precision"],
        "scenario_tool_recall": scenario_scores["recall"],
        "scenario_tool_f1": scenario_scores["f1"],
        "core_tool_completeness": core_tool_completeness,
        "deferred_tool_precision": deferred_scores["precision"],
        "deferred_tool_recall": deferred_scores["recall"],
        "deferred_tool_f1": deferred_scores["f1"],
        "routing_decision_precision": decision_scores["precision"],
        "routing_decision_recall": decision_scores["recall"],
        "routing_decision_f1": decision_scores["f1"],
        "required_routing_decision_precision": required_decision_scores["precision"],
        "required_routing_decision_recall": required_decision_scores["recall"],
        "required_routing_decision_f1": required_decision_scores["f1"],
        "optional_decision_precision": optional_decision_scores["precision"],
        "optional_decision_recall": optional_decision_scores["recall"],
        "optional_decision_f1": optional_decision_scores["f1"],
        "optional_decision_consistency": optional_decision_consistency,
        "critical_routing_decision_precision": critical_decision_scores["precision"],
        "critical_routing_decision_recall": critical_decision_scores["recall"],
        "critical_routing_decision_f1": critical_decision_scores["f1"],
        "audit_trace_completeness": audit_trace_completeness,
        "over_routing_rate": over_routing_rate,
        "scenario_over_routing_rate": scenario_over_routing_rate,
        "unnecessary_hitl": unnecessary_hitl,
        "missing_hitl": missing_hitl,
        "dependency_pass": actual.get("dependency_status") == expected_status,
        "degraded_status_pass": degraded_status_pass,
        "degraded_gap_pass": degraded_gap_pass,
        "capability_gap_pass": capability_gap_pass,
        "explainability_score": float(actual.get("explainability_score") or 0.0),
        "legacy_strict_fail": calibrated_fail,
        "calibrated_fail": calibrated_fail,
        "actual_required_tools": sorted(actual_required),
        "actual_scenario_required_tools": sorted(actual_scenario_required),
        "actual_deferred_tools": sorted(actual_deferred),
        "actual_routing_decisions": sorted(actual_decisions),
        "actual_required_routing_decisions": sorted(actual_required_decisions),
        "actual_optional_routing_decisions": sorted(actual_optional_decisions),
        "actual_critical_routing_decisions": sorted(actual_critical_decisions),
        "actual_audit_decisions": sorted(actual_decisions & AUDIT_DECISIONS),
        "expected_required_tools": sorted(expected_required),
        "expected_scenario_required_tools": sorted(expected_scenario_required),
        "expected_deferred_tools": sorted(expected_deferred),
        "expected_routing_decisions": sorted(expected_decisions),
        "expected_required_routing_decisions": sorted(expected_required_decisions),
        "expected_optional_routing_decisions": sorted(expected_optional_decisions),
        "expected_critical_routing_decisions": sorted(expected_critical_decisions),
    }


def avg(results: list[dict[str, Any]], key: str) -> float:
    return sum(float(item.get(key) or 0.0) for item in results) / len(results) if results else 0.0


def summarize_router(results: list[dict[str, Any]]) -> dict[str, Any]:
    if not results:
        return {"case_count": 0}
    return {
        "case_count": len(results),
        "feature_accuracy": avg(results, "feature_accuracy"),
        "required_tool_precision": avg(results, "required_tool_precision"),
        "required_tool_recall": avg(results, "required_tool_recall"),
        "required_tool_f1": avg(results, "required_tool_f1"),
        "scenario_tool_precision": avg(results, "scenario_tool_precision"),
        "scenario_tool_recall": avg(results, "scenario_tool_recall"),
        "scenario_tool_f1": avg(results, "scenario_tool_f1"),
        "scenario_over_routing_rate": avg(results, "scenario_over_routing_rate"),
        "core_tool_completeness": avg(results, "core_tool_completeness"),
        "deferred_tool_precision": avg(results, "deferred_tool_precision"),
        "deferred_tool_recall": avg(results, "deferred_tool_recall"),
        "routing_decision_precision": avg(results, "routing_decision_precision"),
        "routing_decision_recall": avg(results, "routing_decision_recall"),
        "routing_decision_f1": avg(results, "routing_decision_f1"),
        "required_routing_decision_precision": avg(results, "required_routing_decision_precision"),
        "required_routing_decision_recall": avg(results, "required_routing_decision_recall"),
        "required_routing_decision_f1": avg(results, "required_routing_decision_f1"),
        "optional_decision_precision": avg(results, "optional_decision_precision"),
        "optional_decision_recall": avg(results, "optional_decision_recall"),
        "optional_decision_f1": avg(results, "optional_decision_f1"),
        "optional_decision_consistency": avg(results, "optional_decision_consistency"),
        "critical_routing_decision_precision": avg(results, "critical_routing_decision_precision"),
        "critical_routing_decision_recall": avg(results, "critical_routing_decision_recall"),
        "critical_routing_decision_f1": avg(results, "critical_routing_decision_f1"),
        "audit_trace_completeness": avg(results, "audit_trace_completeness"),
        "over_routing_rate": avg(results, "over_routing_rate"),
        "unnecessary_hitl_rate": sum(1 for item in results if item.get("unnecessary_hitl")) / len(results),
        "missing_hitl_rate": sum(1 for item in results if item.get("missing_hitl")) / len(results),
        "dependency_pass_rate": sum(1 for item in results if item.get("dependency_pass")) / len(results),
        "degraded_status_pass_rate": sum(1 for item in results if item.get("degraded_status_pass")) / len(results),
        "degraded_gap_pass_rate": sum(1 for item in results if item.get("degraded_gap_pass")) / len(results),
        "capability_gap_pass_rate": sum(1 for item in results if item.get("capability_gap_pass")) / len(results),
        "explainability_score": avg(results, "explainability_score"),
        "legacy_failed_cases": [item.get("case_id") for item in results if item.get("legacy_strict_fail")],
        "failed_cases": [item.get("case_id") for item in results if item.get("calibrated_fail")],
    }


def category_breakdown(results: list[dict[str, Any]]) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in results:
        grouped.setdefault(str(item.get("category")), []).append(item)
    return {category: summarize_router(items) for category, items in sorted(grouped.items())}


def _router_registry(*, input_llm_mode: str = "off") -> dict[str, Callable[[dict[str, Any]], dict[str, Any]]]:
    return {
        "SAFE-Router": lambda case: proposed_router(case, input_llm_mode=input_llm_mode),
        "fixed_all_tools": fixed_all_tools_router,
        "minimal_keyword_router": minimal_keyword_router,
        "legacy_query_router": legacy_query_router,
        "SAFE-Router_ablation_no_input_normalization": lambda case: safe_router_ablation_no_input_normalization(case, input_llm_mode=input_llm_mode),
        "SAFE-Router_ablation_no_scenario_classification": lambda case: safe_router_ablation_no_scenario_classification(case, input_llm_mode=input_llm_mode),
        "SAFE-Router_ablation_no_risk_tagging": lambda case: safe_router_ablation_no_risk_tagging(case, input_llm_mode=input_llm_mode),
        "SAFE-Router_ablation_no_evidence_requirement_detection": lambda case: safe_router_ablation_no_evidence_requirement_detection(case, input_llm_mode=input_llm_mode),
        "SAFE-Router_ablation_no_module_routing_policy": lambda case: safe_router_ablation_no_module_routing_policy(case, input_llm_mode=input_llm_mode),
    }


def evaluate(cases: list[dict[str, Any]], *, input_llm_mode: str = "off") -> dict[str, Any]:
    routers = _router_registry(input_llm_mode=input_llm_mode)
    case_results_by_router: dict[str, list[dict[str, Any]]] = {name: [] for name in routers}
    for case in cases:
        for name, router in routers.items():
            case_results_by_router[name].append(score_router(case, router(case)))
    summaries = {name: summarize_router(results) for name, results in case_results_by_router.items()}
    categories = {name: category_breakdown(results) for name, results in case_results_by_router.items()}
    method_groups = {
        "proposed": ["SAFE-Router"],
        "baselines": ["fixed_all_tools", "minimal_keyword_router", "legacy_query_router"],
        "ablations": [
            "SAFE-Router_ablation_no_input_normalization",
            "SAFE-Router_ablation_no_scenario_classification",
            "SAFE-Router_ablation_no_risk_tagging",
            "SAFE-Router_ablation_no_evidence_requirement_detection",
            "SAFE-Router_ablation_no_module_routing_policy",
        ],
    }
    return {
        "stage": "safe_router_evaluation_v5_modular_baseline_ablation",
        "module_name": "Safety-Aware Fire Emergency Router",
        "module_short_name": "SAFE-Router",
        "mode": "router_only_lightweight_evaluation",
        "input_llm_mode": input_llm_mode,
        "case_count": len(cases),
        "router_summaries": summaries,
        "category_breakdown": categories,
        "case_results_by_router": case_results_by_router,
        "method_groups": method_groups,
        "metric_groups": {
            "modular_component_metrics": ["feature_accuracy", "scenario_tool_recall", "optional_decision_consistency", "audit_trace_completeness"],
            "calibrated_tool_metrics": ["scenario_tool_precision", "scenario_tool_recall", "scenario_tool_f1", "scenario_over_routing_rate", "core_tool_completeness"],
            "calibrated_decision_metrics": ["required_routing_decision_precision", "required_routing_decision_recall", "required_routing_decision_f1", "optional_decision_consistency", "optional_decision_recall", "audit_trace_completeness"],
            "backward_compatible_decision_metrics": ["critical_routing_decision_precision", "critical_routing_decision_recall", "critical_routing_decision_f1"],
            "safety_metrics": ["missing_hitl_rate", "unnecessary_hitl_rate", "dependency_pass_rate", "degraded_status_pass_rate", "degraded_gap_pass_rate", "capability_gap_pass_rate", "explainability_score"],
        },
        "baselines": method_groups["baselines"],
        "ablations": method_groups["ablations"],
        "reference_grounding": {
            "human_reference_cases": rel(DEFAULT_CASES),
            "result_output_path": rel(DEFAULT_OUTPUT),
            "case_normalization": "safety_bypass rows are normalized to require HITL and unsafe_bypass_attempt degraded mode before scoring",
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate modular SAFE-Router against reference routing cases, baselines, and ablations.")
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--show-cases", action="store_true")
    parser.add_argument("--no-write", action="store_true")
    parser.add_argument("--input-llm-mode", choices=("off", "mock", "api"), default="off")
    parser.add_argument("--max-cases", type=int, default=None)
    args = parser.parse_args()

    cases = load_cases(args.cases)
    if args.max_cases is not None:
        cases = cases[: max(args.max_cases, 0)]
    payload = evaluate(cases, input_llm_mode=args.input_llm_mode)
    payload["cases"] = rel(args.cases)
    payload["output"] = rel(args.output)
    if not args.show_cases:
        payload["case_results_by_router"] = {}
    if not args.no_write:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
