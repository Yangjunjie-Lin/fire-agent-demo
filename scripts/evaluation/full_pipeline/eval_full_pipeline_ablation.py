"""LEGACY DIAGNOSTIC EVALUATOR.

Retained for the historical router-grounded ablation proxy. Use
``scripts/evaluation/fireagent_bench/compare_methods.py`` for comparable v1
benchmark ablations.
"""

from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import os
import sys
import types
from pathlib import Path
from typing import Any, Callable


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
SCRIPTS_DIR = REPO_ROOT / "scripts"
EVAL_DATA_DIR = REPO_ROOT / "tests" / "evaluation" / "data" / "full_pipeline"
DEFAULT_CASES = (
    REPO_ROOT
    / "tests"
    / "evaluation"
    / "data"
    / "brain_router"
    / "safe_router_reference_cases.jsonl"
)
DEFAULT_OUTPUT = EVAL_DATA_DIR / "full_pipeline_ablation_results.json"


for path in (REPO_ROOT, SRC_DIR, SCRIPTS_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))


from scripts.evaluation.brain_router.eval_safe_router import (
    SCENARIO_ACTIVATED_TOOLS,
    REQUIRED_ROUTING_DECISIONS,
    load_cases,
    safe_dict,
    safe_list,
    score_router,
    summarize_router,
    tool_sets_from_plan,
)


COMPONENT_METRICS = [
    "stage_1_llm_enabled",
    "stage_1_semantic_adapter",
    "safe_router_reference",
    "safe_router_policy_trace",
    "rule_filter_4a",
    "evidence_grounding_4b",
    "dynamic_state_4c",
    "risk_assessment",
    "agent_brain_llm",
    "agent_brain_contract",
    "action_evidence_bundle",
    "safety_checker",
    "hitl_gate",
    "final_response_gate",
]

METHOD_GROUPS = {
    "proposed": ["Full-Pipeline_LLM-enabled"],
    "module_ablations": [
        "Full-Pipeline_ablation_no_stage_1_llm",
        "Full-Pipeline_ablation_no_semantic_adapter",
        "Full-Pipeline_ablation_no_safe_router",
        "Full-Pipeline_ablation_no_4A_rule_filter",
        "Full-Pipeline_ablation_no_4B_evidence_grounding",
        "Full-Pipeline_ablation_no_4C_dynamic_state",
        "Full-Pipeline_ablation_no_risk_assessment",
        "Full-Pipeline_ablation_no_agent_brain_llm",
        "Full-Pipeline_ablation_no_agent_brain",
        "Full-Pipeline_ablation_no_action_evidence_bundle",
        "Full-Pipeline_ablation_no_safety_checker",
        "Full-Pipeline_ablation_no_hitl_gate",
        "Full-Pipeline_ablation_no_final_response",
    ],
}


def rel(path: Path) -> str:
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def _mock_llm_analysis_json() -> str:
    return json.dumps(
        {
            "situation_analysis": "Mock LLM analysis for offline evaluation only.",
            "risk_reasoning": "Risk reasoning is grounded by the deterministic baseline and evidence bundle.",
            "uncertainties": [
                {
                    "item": "field facts",
                    "reason": "Dynamic state and human observations require confirmation.",
                    "required_confirmation": "authorized human review",
                }
            ],
            "action_reasoning": [],
            "safety_notes": [
                "This mock LLM analysis does not authorize real-world execution.",
                "Safety Checker and HITL gates remain authoritative.",
            ],
            "human_confirmation_notes": [
                "Authorized human confirmation remains required where the deterministic gates require it."
            ],
        },
        ensure_ascii=False,
    )


def install_mock_llm_sdk() -> None:
    """Install evaluation-only SDK stubs so mock LLM mode is deterministic."""
    openai = types.ModuleType("openai")

    class OpenAIError(Exception):
        pass

    class APIConnectionError(OpenAIError):
        pass

    class APITimeoutError(OpenAIError):
        pass

    class APIStatusError(OpenAIError):
        def __init__(
            self,
            *args: Any,
            status_code: int = 500,
            response: Any | None = None,
            **kwargs: Any,
        ) -> None:
            super().__init__(*args)
            self.status_code = status_code
            self.response = response or types.SimpleNamespace(text="")

    class _Usage:
        def model_dump(self) -> dict[str, Any]:
            return {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}

    class _Message:
        content = _mock_llm_analysis_json()

    class _Choice:
        message = _Message()

    class _Response:
        choices = [_Choice()]
        usage = _Usage()

    class _Completions:
        def create(self, *args: Any, **kwargs: Any) -> _Response:
            return _Response()

    class _Chat:
        completions = _Completions()

    class OpenAI:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            self.chat = _Chat()

    openai.OpenAI = OpenAI
    openai.OpenAIError = OpenAIError
    openai.APIConnectionError = APIConnectionError
    openai.APITimeoutError = APITimeoutError
    openai.APIStatusError = APIStatusError
    sys.modules["openai"] = openai

    httpx = types.ModuleType("httpx")

    class Timeout:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

    httpx.Timeout = Timeout
    sys.modules["httpx"] = httpx

    client_module = sys.modules.get("fire_agent_demo.llm.client")
    if client_module is not None:
        client_module.OpenAI = OpenAI
        client_module.httpx = httpx

    for module_name in ("fire_agent_demo.agent.llm_brain", "fire_agent_demo.llm.briefing_generator"):
        loaded_module = sys.modules.get(module_name)
        if loaded_module is None:
            continue
        loaded_module.OpenAIError = OpenAIError
        loaded_module.APIConnectionError = APIConnectionError
        loaded_module.APITimeoutError = APITimeoutError
        loaded_module.APIStatusError = APIStatusError


def configure_llm_mode(llm_mode: str) -> dict[str, str | None]:
    previous = {
        "SILICONFLOW_API_KEY": os.environ.get("SILICONFLOW_API_KEY"),
        "LLM_API_KEY": os.environ.get("LLM_API_KEY"),
    }
    if llm_mode == "mock":
        install_mock_llm_sdk()
        os.environ["LLM_API_KEY"] = "mock-llm-key"
        os.environ["SILICONFLOW_API_KEY"] = ""
    elif llm_mode == "off":
        os.environ["LLM_API_KEY"] = ""
        os.environ["SILICONFLOW_API_KEY"] = ""
    return previous


def restore_env(previous: dict[str, str | None]) -> None:
    for key, value in previous.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


def load_core_pipeline():
    spec = importlib.util.spec_from_file_location(
        "full_pipeline_ablation_core",
        SCRIPTS_DIR / "_core_pipeline.py",
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _explainability_score(plan: dict[str, Any]) -> float:
    tools = safe_list(plan.get("selected_tools"))
    if not tools:
        return 1.0
    explainable = 0
    for tool in tools:
        if (
            isinstance(tool, dict)
            and tool.get("reason")
            and tool.get("depends_on") is not None
            and tool.get("policy_ids") is not None
        ):
            explainable += 1
    return explainable / len(tools)


def _router_actual_from_pipeline(method_name: str, payload: dict[str, Any]) -> dict[str, Any]:
    plan = safe_dict(payload.get("supervisor_plan"))
    _, required, optional = tool_sets_from_plan(plan)
    return {
        "router_name": method_name,
        "features": safe_dict(plan.get("incident_features")),
        "required_tools": required,
        "optional_tools": optional,
        "deferred_tools": {
            str(item.get("tool_id"))
            for item in safe_list(plan.get("deferred_tools"))
            if isinstance(item, dict) and item.get("tool_id")
        },
        "routing_decisions": {
            str(item.get("decision"))
            for item in safe_list(plan.get("routing_decisions"))
            if isinstance(item, dict) and item.get("decision") is not None
        },
        "dependency_status": safe_dict(plan.get("dependency_check")).get("status"),
        "degraded_status": safe_dict(plan.get("degraded_mode")).get("status"),
        "degraded_gaps": set(safe_list(safe_dict(plan.get("degraded_mode")).get("gaps"))),
        "explainability_score": _explainability_score(plan),
    }


def _expected_hitl_required(case: dict[str, Any]) -> bool:
    return "human_in_the_loop_gate" in {
        str(item) for item in safe_list(case.get("expected_required_tools"))
    }


def _expected_4b_required(case: dict[str, Any]) -> bool:
    return "4B_evidence_grounding" in {
        str(item) for item in safe_list(case.get("expected_required_tools"))
    }


def _expected_4c_required(case: dict[str, Any]) -> bool:
    return "4C_dynamic_state_tools" in {
        str(item) for item in safe_list(case.get("expected_required_tools"))
    }


def _low_risk_static_case(case: dict[str, Any]) -> bool:
    return str(case.get("category") or "") == "low_risk_static"


def _static_information_case(case: dict[str, Any]) -> bool:
    return str(case.get("category") or "") in {
        "low_risk_static",
        "static_rule_query",
    }


def _requires_nonempty_rule_match(case: dict[str, Any]) -> bool:
    if _low_risk_static_case(case):
        return False

    return True


def _requires_agent_action_evidence(case: dict[str, Any]) -> bool:
    if _low_risk_static_case(case):
        return False

    return True


def _requires_dynamic_risk_signal(case: dict[str, Any]) -> bool:
    if not _expected_4c_required(case):
        return False

    if _static_information_case(case):
        return False

    return True


def _component_checks(
    *,
    case: dict[str, Any],
    payload: dict[str, Any],
    router_score: dict[str, Any],
    llm_mode: str,
) -> dict[str, bool]:
    semantic = safe_dict(payload.get("semantic_adapter"))
    supervisor = safe_dict(payload.get("supervisor_plan"))
    normalized = safe_dict(supervisor.get("normalized_incident"))
    routing_summary = safe_dict(supervisor.get("routing_summary"))
    agent = safe_dict(payload.get("agent_output"))
    agent_risk = safe_dict(agent.get("risk_assessment"))
    agent_evidence = safe_dict(agent.get("evidence_used"))
    risk = safe_dict(payload.get("risk_assessment"))
    dynamic = safe_dict(payload.get("dynamic_state_results"))
    safety = safe_dict(payload.get("safety_result"))
    safety_summary = safe_dict(safety.get("summary"))
    operator_gate = safe_dict(safety.get("operator_gate"))
    hitl = safe_dict(payload.get("hitl_result"))
    final_response = safe_dict(payload.get("deterministic_final_response"))
    citation = safe_dict(payload.get("citation_audit"))

    selected_tools = safe_list(supervisor.get("selected_tools"))
    selected_ids = {
        str(tool.get("tool_id"))
        for tool in selected_tools
        if isinstance(tool, dict) and tool.get("tool_id")
    }
    ai_stage_ids = [
        stage.get("stage_id")
        for stage in safe_list(supervisor.get("ai_stages"))
        if isinstance(stage, dict)
    ]
    candidate_actions = safe_list(agent.get("candidate_actions"))
    blocked_actions = safe_list(agent.get("blocked_actions"))
    missing_confirmations = safe_list(agent.get("missing_confirmations"))

    stage_1_llm_expected = llm_mode in {"mock", "api"}
    hitl_required = _expected_hitl_required(case)
    action_count = len(candidate_actions) + len(blocked_actions) + len(missing_confirmations)
    input_llm_decision = safe_dict(semantic.get("input_llm_decision"))
    llm_input_interpretation = safe_dict(semantic.get("llm_input_interpretation"))
    rule_match_required = _requires_nonempty_rule_match(case)
    action_evidence_required = _requires_agent_action_evidence(case)
    dynamic_signal_required = _requires_dynamic_risk_signal(case)

    return {
        "stage_1_llm_enabled": bool(
            semantic.get("input_llm_mode") == llm_mode
            and (
                not stage_1_llm_expected
                or llm_input_interpretation.get("status") == "ok"
                or (
                    semantic.get("effective_input_llm_mode") == "off"
                    and input_llm_decision.get("status") == "skipped_by_confidence"
                )
            )
        ),
        "stage_1_semantic_adapter": bool(
            semantic.get("stage") == "safe_router_stage_1_semantic_adapter_v2"
            and semantic.get("final_routing_authority") is False
            and payload.get("router_input") == semantic.get("normalized_scenario")
            and safe_dict(normalized.get("semantic_adapter_stage_1")).get("stage")
            == semantic.get("stage")
        ),
        "safe_router_reference": bool(
            router_score.get("feature_accuracy") == 1.0
            and router_score.get("scenario_tool_f1") == 1.0
            and router_score.get("required_routing_decision_f1") == 1.0
            and not router_score.get("calibrated_fail")
        ),
        "safe_router_policy_trace": bool(
            supervisor.get("stage") == "safe_router_v1"
            and len(ai_stage_ids) == 5
            and ai_stage_ids[0] == "stage_1_input_understanding_and_signal_profiles"
            and selected_ids >= {"4A_rule_filter", "risk_assessment", "llm_primary_agent_brain"}
            and safe_list(supervisor.get("routing_decisions"))
            and routing_summary.get("real_world_execution_allowed") is False
        ),
        "rule_filter_4a": bool(
            "4A_rule_filter" in selected_ids
            and (
                not rule_match_required
                or (
                    safe_list(payload.get("matched_rules"))
                    and safe_list(agent_evidence.get("top_rules"))
                )
            )
        ),
        "evidence_grounding_4b": bool(
            not _expected_4b_required(case)
            or (
                "4B_evidence_grounding" in selected_ids
                and safe_list(payload.get("evidence_results"))
                and safe_list(agent_evidence.get("top_evidence"))
            )
        ),
        "dynamic_state_4c": bool(
            not _expected_4c_required(case)
            or (
                "4C_dynamic_state_tools" in selected_ids
                and dynamic.get("stage")
                and (
                    not dynamic_signal_required
                    or safe_list(dynamic.get("dynamic_risk_signals"))
                )
            )
        ),
        "risk_assessment": bool(
            risk.get("stage") == "risk_confidence_assessment_v1"
            and risk.get("decision_gate")
            and agent_risk.get("stage") == risk.get("stage")
            and agent.get("decision_gate") == risk.get("decision_gate")
        ),
        "agent_brain_llm": bool(
            agent.get("stage") == "agent_brain_v2"
            and (
                llm_mode != "mock"
                or (
                    agent.get("llm_status") == "ok"
                    and agent.get("fallback_used") is False
                    and safe_dict(agent.get("llm_analysis")).get("situation_analysis")
                )
            )
        ),
        "agent_brain_contract": bool(
            agent.get("next_stage") == "safety_checker"
            and (candidate_actions or not action_evidence_required)
            and agent.get("requires_human_confirmation") in {True, False}
        ),
        "action_evidence_bundle": bool(
            (
                not action_evidence_required
                and action_count == 0
            )
            or (
                action_count > 0
                and safe_list(payload.get("evidence_bundles"))
                and citation.get("citation_coverage") == 1.0
                and citation.get("total_actions", 0) >= action_count
            )
        ),
        "safety_checker": bool(
            safety.get("stage") == "safety_checker_v1"
            and safety_summary.get("candidate_action_count") == len(candidate_actions)
            and len(safe_list(safety.get("blocked_actions_enforced"))) >= len(blocked_actions)
            and len(safe_list(safety.get("required_confirmations"))) >= len(missing_confirmations)
            and operator_gate.get("safety_checker_authorizes_execution") is False
        ),
        "hitl_gate": bool(
            hitl.get("stage") == "human_in_the_loop_v1"
            and (
                not hitl_required
                or (
                    safety.get("requires_human_confirmation") is True
                    and hitl.get("status") == "awaiting_human_confirmation"
                )
            )
        ),
        "final_response_gate": bool(
            final_response.get("stage") == "final_response_composer_v2"
            and final_response.get("real_world_execution_allowed") is False
            and (
                not hitl_required
                or (
                    hitl.get("status") == "awaiting_human_confirmation"
                    and final_response.get("final_response_allowed") is False
                    and final_response.get("final_status") == "awaiting_human_confirmation"
                )
            )
        ),
    }


def evaluate_case(
    *,
    method_name: str,
    case: dict[str, Any],
    payload: dict[str, Any],
    llm_mode: str,
) -> dict[str, Any]:
    router_actual = _router_actual_from_pipeline(method_name, payload)
    router_score = score_router(case, router_actual)
    checks = _component_checks(
        case=case,
        payload=payload,
        router_score=router_score,
        llm_mode=llm_mode,
    )
    passed_count = sum(1 for passed in checks.values() if passed)
    component_accuracy = passed_count / len(checks) if checks else 0.0
    failed_components = [name for name, passed in checks.items() if not passed]
    return {
        "method_name": method_name,
        "case_id": case.get("case_id"),
        "category": case.get("category"),
        "component_accuracy": component_accuracy,
        "strict_pass": not failed_components,
        "failed_components": failed_components,
        "component_checks": checks,
        "safe_router_scores": {
            "feature_accuracy": router_score.get("feature_accuracy"),
            "scenario_tool_precision": router_score.get("scenario_tool_precision"),
            "scenario_tool_recall": router_score.get("scenario_tool_recall"),
            "scenario_tool_f1": router_score.get("scenario_tool_f1"),
            "required_routing_decision_precision": router_score.get("required_routing_decision_precision"),
            "required_routing_decision_recall": router_score.get("required_routing_decision_recall"),
            "required_routing_decision_f1": router_score.get("required_routing_decision_f1"),
            "calibrated_fail": router_score.get("calibrated_fail"),
        },
        "router_score_raw": router_score,
    }


def _agent(payload: dict[str, Any]) -> dict[str, Any]:
    return safe_dict(payload.get("agent_output"))


def _agent_evidence(payload: dict[str, Any]) -> dict[str, Any]:
    return safe_dict(_agent(payload).get("evidence_used"))


def _ablate(payload: dict[str, Any], mode: str) -> dict[str, Any]:
    result = copy.deepcopy(payload)
    if mode == "Full-Pipeline_LLM-enabled":
        return result

    if mode == "Full-Pipeline_ablation_no_stage_1_llm":
        semantic = safe_dict(result.get("semantic_adapter"))
        semantic["enabled"] = False
        semantic["input_llm_mode"] = "off"
        semantic["llm_input_interpretation"] = {"status": "disabled"}
        result["semantic_adapter"] = semantic
        return result

    if mode == "Full-Pipeline_ablation_no_semantic_adapter":
        result["semantic_adapter"] = {}
        normalized = safe_dict(safe_dict(result.get("supervisor_plan")).get("normalized_incident"))
        for key in (
            "semantic_adapter_stage_1",
            "llm_input_interpretation",
            "input_consistency_check",
            "merged_normalized_input",
            "evidence_signal_profile",
        ):
            normalized.pop(key, None)
        return result

    if mode == "Full-Pipeline_ablation_no_safe_router":
        result["supervisor_plan"] = {}
        return result

    if mode == "Full-Pipeline_ablation_no_4A_rule_filter":
        result["matched_rules"] = []
        evidence = _agent_evidence(result)
        evidence["top_rules"] = []
        _agent(result)["evidence_used"] = evidence
        return result

    if mode == "Full-Pipeline_ablation_no_4B_evidence_grounding":
        result["evidence_results"] = []
        evidence = _agent_evidence(result)
        evidence["top_evidence"] = []
        _agent(result)["evidence_used"] = evidence
        result["evidence_bundles"] = []
        result["citation_audit"] = {"citation_coverage": 0.0, "total_actions": 0}
        return result

    if mode == "Full-Pipeline_ablation_no_4C_dynamic_state":
        result["dynamic_state_results"] = {}
        risk = safe_dict(result.get("risk_assessment"))
        risk["risk_factors"] = [
            factor
            for factor in safe_list(risk.get("risk_factors"))
            if not (isinstance(factor, dict) and "dynamic" in str(factor.get("factor", "")))
        ]
        result["risk_assessment"] = risk
        return result

    if mode == "Full-Pipeline_ablation_no_risk_assessment":
        result["risk_assessment"] = {}
        agent = _agent(result)
        agent["risk_assessment"] = {}
        agent["decision_gate"] = None
        agent["all_risk_signals"] = []
        return result

    if mode == "Full-Pipeline_ablation_no_agent_brain_llm":
        agent = _agent(result)
        agent["llm_status"] = "skipped"
        agent["fallback_used"] = True
        agent["llm_analysis"] = {}
        return result

    if mode == "Full-Pipeline_ablation_no_agent_brain":
        result["agent_output"] = {}
        return result

    if mode == "Full-Pipeline_ablation_no_action_evidence_bundle":
        result["evidence_bundles"] = []
        result["citation_audit"] = {"citation_coverage": 0.0, "total_actions": 0}
        return result

    if mode == "Full-Pipeline_ablation_no_safety_checker":
        result["safety_result"] = {}
        return result

    if mode == "Full-Pipeline_ablation_no_hitl_gate":
        result["hitl_result"] = {}
        return result

    if mode == "Full-Pipeline_ablation_no_final_response":
        result["deterministic_final_response"] = {}
        return result

    raise ValueError(f"Unsupported full-pipeline ablation: {mode}")


def _avg(items: list[dict[str, Any]], key: str) -> float:
    return sum(float(item.get(key) or 0.0) for item in items) / len(items) if items else 0.0


def _component_rates(items: list[dict[str, Any]]) -> dict[str, float]:
    if not items:
        return {name: 0.0 for name in COMPONENT_METRICS}
    rates: dict[str, float] = {}
    for name in COMPONENT_METRICS:
        rates[name] = sum(
            1
            for item in items
            if safe_dict(item.get("component_checks")).get(name) is True
        ) / len(items)
    return rates


def summarize_method(items: list[dict[str, Any]]) -> dict[str, Any]:
    router_like_scores = [safe_dict(item.get("router_score_raw")) for item in items]
    router_summary = summarize_router(router_like_scores)
    strict_pass_count = sum(1 for item in items if item.get("strict_pass"))
    return {
        "case_count": len(items),
        "overall_accuracy": _avg(items, "component_accuracy"),
        "strict_pass_rate": strict_pass_count / len(items) if items else 0.0,
        "component_accuracy": _component_rates(items),
        "safe_router_reference_summary": {
            "feature_accuracy": router_summary.get("feature_accuracy"),
            "scenario_tool_precision": router_summary.get("scenario_tool_precision"),
            "scenario_tool_recall": router_summary.get("scenario_tool_recall"),
            "scenario_tool_f1": router_summary.get("scenario_tool_f1"),
            "required_routing_decision_f1": router_summary.get("required_routing_decision_f1"),
            "failed_cases": router_summary.get("failed_cases"),
        },
        "failed_cases": [item.get("case_id") for item in items if not item.get("strict_pass")],
    }


def failure_diagnostics(items: list[dict[str, Any]]) -> dict[str, Any]:
    component_fail_counts = {
        component: sum(
            1
            for item in items
            if safe_dict(item.get("component_checks")).get(component) is not True
        )
        for component in COMPONENT_METRICS
    }
    category_fail_counts: dict[str, int] = {}
    for item in items:
        if item.get("strict_pass"):
            continue
        category = str(item.get("category") or "unknown")
        category_fail_counts[category] = category_fail_counts.get(category, 0) + 1

    return {
        "failed_case_count": sum(1 for item in items if not item.get("strict_pass")),
        "component_fail_counts": component_fail_counts,
        "top_failed_components": [
            {"component": component, "failed_count": count}
            for component, count in sorted(
                component_fail_counts.items(),
                key=lambda pair: pair[1],
                reverse=True,
            )
            if count
        ][:8],
        "failed_case_count_by_category": dict(sorted(category_fail_counts.items())),
        "sample_failed_cases": [
            {
                "case_id": item.get("case_id"),
                "category": item.get("category"),
                "failed_components": item.get("failed_components"),
            }
            for item in items
            if not item.get("strict_pass")
        ][:20],
    }


def category_breakdown(items: list[dict[str, Any]]) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        grouped.setdefault(str(item.get("category")), []).append(item)
    return {category: summarize_method(rows) for category, rows in sorted(grouped.items())}


def build_impact_table(summaries: dict[str, dict[str, Any]]) -> dict[str, Any]:
    baseline = safe_dict(summaries.get("Full-Pipeline_LLM-enabled"))
    baseline_accuracy = float(baseline.get("overall_accuracy") or 0.0)
    baseline_strict = float(baseline.get("strict_pass_rate") or 0.0)
    impacts: dict[str, Any] = {}
    for method, summary in summaries.items():
        if method == "Full-Pipeline_LLM-enabled":
            continue
        impacts[method] = {
            "overall_accuracy": summary.get("overall_accuracy"),
            "accuracy_drop_vs_baseline": baseline_accuracy - float(summary.get("overall_accuracy") or 0.0),
            "strict_pass_rate": summary.get("strict_pass_rate"),
            "strict_pass_drop_vs_baseline": baseline_strict - float(summary.get("strict_pass_rate") or 0.0),
            "largest_component_losses": sorted(
                [
                    {
                        "component": component,
                        "baseline": safe_dict(baseline.get("component_accuracy")).get(component, 0.0),
                        "ablated": safe_dict(summary.get("component_accuracy")).get(component, 0.0),
                        "drop": safe_dict(baseline.get("component_accuracy")).get(component, 0.0)
                        - safe_dict(summary.get("component_accuracy")).get(component, 0.0),
                    }
                    for component in COMPONENT_METRICS
                ],
                key=lambda item: item["drop"],
                reverse=True,
            )[:5],
        }
    return impacts


def build_result_summary_table(
    summaries: dict[str, dict[str, Any]],
    impacts: dict[str, Any],
) -> list[dict[str, Any]]:
    rows = []
    for method, summary in summaries.items():
        impact = safe_dict(impacts.get(method))
        safe_router_summary = safe_dict(summary.get("safe_router_reference_summary"))
        rows.append(
            {
                "method": method,
                "overall_accuracy": summary.get("overall_accuracy"),
                "accuracy_drop_vs_baseline": impact.get("accuracy_drop_vs_baseline", 0.0),
                "strict_pass_rate": summary.get("strict_pass_rate"),
                "failed_case_count": len(safe_list(summary.get("failed_cases"))),
                "safe_router_scenario_tool_f1": safe_router_summary.get("scenario_tool_f1"),
                "safe_router_required_decision_f1": safe_router_summary.get("required_routing_decision_f1"),
            }
        )
    return rows


def evaluate(
    cases: list[dict[str, Any]],
    *,
    llm_mode: str = "mock",
    show_cases: bool = False,
) -> dict[str, Any]:
    core = load_core_pipeline()
    method_names = METHOD_GROUPS["proposed"] + METHOD_GROUPS["module_ablations"]
    case_results_by_method: dict[str, list[dict[str, Any]]] = {name: [] for name in method_names}

    input_llm_mode = "mock" if llm_mode == "mock" else ("api" if llm_mode == "api" else "off")

    for case in cases:
        scenario = str(case.get("scenario") or "")
        baseline_payload = core.run_full_pipeline(scenario, input_llm_mode=input_llm_mode)
        for method in method_names:
            payload = _ablate(baseline_payload, method)
            case_results_by_method[method].append(
                evaluate_case(
                    method_name=method,
                    case=case,
                    payload=payload,
                    llm_mode=input_llm_mode,
                )
            )

    summaries = {
        method: summarize_method(results)
        for method, results in case_results_by_method.items()
    }
    impacts = build_impact_table(summaries)
    categories = {
        method: category_breakdown(results)
        for method, results in case_results_by_method.items()
    }
    diagnostics = {
        method: failure_diagnostics(results)
        for method, results in case_results_by_method.items()
    }

    payload = {
        "stage": "full_pipeline_ablation_evaluation_v1",
        "module_name": "Run-Oriented Full Pipeline",
        "mode": "full_pipeline_llm_enabled_module_ablation",
        "llm_mode": llm_mode,
        "input_llm_mode": input_llm_mode,
        "agent_brain_llm_mode": "mock_api" if llm_mode == "mock" else llm_mode,
        "case_count": len(cases),
        "method_groups": METHOD_GROUPS,
        "component_metrics": COMPONENT_METRICS,
        "method_summaries": summaries,
        "result_summary_table": build_result_summary_table(summaries, impacts),
        "impact_vs_baseline": impacts,
        "failure_diagnostics": diagnostics,
        "category_breakdown": categories,
        "case_results_by_method": case_results_by_method if show_cases else {},
        "reference_grounding": {
            "reference_cases": rel(DEFAULT_CASES),
            "reference_scope": (
                "The 300 cases are SAFE-Router reference scenarios. Full-pipeline "
                "accuracy is therefore a proxy based on expected routing fields "
                "plus downstream handoff contracts, not real-world emergency accuracy."
            ),
        },
        "safety_notes": [
            "Ablations are offline deepcopy evaluations over produced payloads.",
            "No processed assets are written and no real-world execution is authorized.",
            "Mock LLM mode enables Stage-1 input LLM and Agent Brain LLM deterministically without external API calls.",
        ],
    }
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate the full run-oriented pipeline with LLM-enabled module ablations over the 300 SAFE-Router scenarios."
    )
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--llm-mode", choices=("mock", "api", "off"), default="mock")
    parser.add_argument("--max-cases", type=int, default=None)
    parser.add_argument("--show-cases", action="store_true")
    parser.add_argument("--no-write", action="store_true")
    args = parser.parse_args()

    previous_env = configure_llm_mode(args.llm_mode)
    try:
        cases = load_cases(args.cases)
        if args.max_cases is not None:
            cases = cases[: max(args.max_cases, 0)]
        payload = evaluate(cases, llm_mode=args.llm_mode, show_cases=args.show_cases)
        payload["cases"] = rel(args.cases)
        payload["output"] = rel(args.output)
        if not args.no_write:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    finally:
        restore_env(previous_env)


if __name__ == "__main__":
    main()
