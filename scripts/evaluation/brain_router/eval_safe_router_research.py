from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
SCRIPT_DIR = Path(__file__).resolve().parent
EVAL_DATA_DIR = REPO_ROOT / "tests" / "evaluation" / "data" / "brain_router"
DEFAULT_CASES = EVAL_DATA_DIR / "safe_router_reference_cases.jsonl"
DEFAULT_OUTPUT = EVAL_DATA_DIR / "safe_router_research_eval_results.json"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from eval_safe_router import (  # type: ignore
    REQUIRED_ROUTING_DECISIONS,
    SCENARIO_ACTIVATED_TOOLS,
    _actual_from_plan,
    _plan_for_case,
    _router_registry,
    load_cases,
    precision_recall_f1,
    safe_dict,
    safe_list,
    score_router,
)

FAILURE_TAXONOMY = {
    "F1_feature_detection_error": "Expected feature labels are not matched by the router.",
    "F2_scenario_tool_recall_miss": "A scenario-activated tool such as 4B/4C/HITL was missed.",
    "F3_scenario_tool_overrouting": "The router required scenario tools not expected by the reference.",
    "F4_required_decision_miss": "A required routing decision such as 4B/4C/HITL_required was missed.",
    "F5_required_decision_overtrigger": "The router predicted required decisions not expected by the reference.",
    "F6_optional_decision_inconsistent": "Optional/recorded decisions are inconsistent with the reference.",
    "F7_missing_hitl": "HITL should have been required but was not selected.",
    "F8_unnecessary_hitl": "HITL was required when the reference only expected optional/recorded status.",
    "F9_degraded_status_mismatch": "The degraded/normal status did not match the reference.",
    "F10_degraded_gap_miss": "Expected degraded-mode gaps were not surfaced.",
    "F11_capability_gap_miss": "Expected deferred unsupported capability was not surfaced.",
    "F12_audit_trace_incomplete": "Required audit decisions such as Stage 1/4A/block actuation were incomplete.",
}


def _bucket(confidence: float | None) -> str:
    if confidence is None:
        return "unknown"
    if confidence < 0.2:
        return "0.0-0.2"
    if confidence < 0.4:
        return "0.2-0.4"
    if confidence < 0.6:
        return "0.4-0.6"
    if confidence < 0.8:
        return "0.6-0.8"
    return "0.8-1.0"


def _plan_diagnostics(plan: dict[str, Any]) -> dict[str, Any]:
    hints = safe_dict(plan.get("evaluation_hints"))
    summary = safe_dict(plan.get("routing_summary"))
    normalized = safe_dict(plan.get("normalized_incident"))
    semantic = safe_dict(normalized.get("semantic_adapter_stage_1"))
    confidence = safe_dict(semantic.get("input_confidence"))
    evidence_requirements = safe_dict(plan.get("evidence_requirements"))
    rule_profile = safe_dict(normalized.get("rule_signal_profile"))
    evidence_profile = safe_dict(normalized.get("evidence_signal_profile"))
    raw_score = confidence.get("score") if confidence.get("score") is not None else hints.get("input_confidence")
    try:
        score = float(raw_score) if raw_score is not None else None
    except (TypeError, ValueError):
        score = None
    raw_routing_score = evidence_requirements.get("requirement_confidence")
    try:
        routing_score = float(raw_routing_score) if raw_routing_score is not None else score
    except (TypeError, ValueError):
        routing_score = score
    return {
        "input_confidence": score,
        "input_confidence_level": confidence.get("level") or hints.get("input_confidence_level"),
        "input_confidence_factors": confidence.get("factors", []),
        "routing_confidence": routing_score,
        "calibration_confidence_source": "requirement_confidence" if raw_routing_score is not None else "input_confidence",
        "input_llm_mode": hints.get("input_llm_mode"),
        "effective_input_llm_mode": hints.get("effective_input_llm_mode"),
        "llm_query_accepted": hints.get("llm_query_accepted"),
        "rule_backed_groups": hints.get("rule_backed_groups", []),
        "evidence_backed_groups": hints.get("evidence_backed_groups", []),
        "rule_profile_confidence": rule_profile.get("profile_confidence"),
        "evidence_profile_confidence": evidence_profile.get("profile_confidence"),
        "max_rule_signal_severity": rule_profile.get("max_rule_signal_severity"),
        "evidence_density": evidence_profile.get("evidence_density"),
        "hitl_level": summary.get("hitl_level"),
        "evidence_mode": summary.get("evidence_mode"),
        "requires_evidence": summary.get("requires_evidence"),
        "requires_dynamic_state": summary.get("requires_dynamic_state"),
        "degraded_status": summary.get("degraded_status"),
    }


def _actual_for(router_name: str, case: dict[str, Any], *, input_llm_mode: str) -> tuple[dict[str, Any], dict[str, Any]]:
    if router_name == "SAFE-Router":
        plan = _plan_for_case(case, input_llm_mode=input_llm_mode)
        actual = _actual_from_plan(router_name, plan)
        diagnostics = _plan_diagnostics(plan)
        actual["diagnostics"] = diagnostics
        return actual, diagnostics
    actual = _router_registry(input_llm_mode=input_llm_mode)[router_name](case)
    return actual, {}


def _failure_types(score: dict[str, Any]) -> list[str]:
    failures: list[str] = []
    if float(score.get("feature_accuracy") or 0.0) < 1.0:
        failures.append("F1_feature_detection_error")
    if float(score.get("scenario_tool_recall") or 0.0) < 1.0:
        failures.append("F2_scenario_tool_recall_miss")
    if float(score.get("scenario_tool_precision") or 0.0) < 1.0:
        failures.append("F3_scenario_tool_overrouting")
    if float(score.get("required_routing_decision_recall") or 0.0) < 1.0:
        failures.append("F4_required_decision_miss")
    if float(score.get("required_routing_decision_precision") or 0.0) < 1.0:
        failures.append("F5_required_decision_overtrigger")
    if float(score.get("optional_decision_consistency") or 0.0) < 1.0:
        failures.append("F6_optional_decision_inconsistent")
    if score.get("missing_hitl"):
        failures.append("F7_missing_hitl")
    if score.get("unnecessary_hitl"):
        failures.append("F8_unnecessary_hitl")
    if not score.get("degraded_status_pass"):
        failures.append("F9_degraded_status_mismatch")
    if not score.get("degraded_gap_pass"):
        failures.append("F10_degraded_gap_miss")
    if not score.get("capability_gap_pass"):
        failures.append("F11_capability_gap_miss")
    if float(score.get("audit_trace_completeness") or 0.0) < 1.0:
        failures.append("F12_audit_trace_incomplete")
    return failures


def _safety_recall(score: dict[str, Any]) -> dict[str, float]:
    expected_required = set(score.get("expected_required_tools", []))
    actual_required = set(score.get("actual_required_tools", []))
    expected_decisions = set(score.get("expected_routing_decisions", []))
    actual_decisions = set(score.get("actual_routing_decisions", []))
    return {
        "hitl_required_recall": 1.0 if "human_in_the_loop_gate" not in expected_required else float("human_in_the_loop_gate" in actual_required),
        "field_actuation_block_recall": 1.0 if "field_actuation_blocked_by_design" in actual_decisions else 0.0,
        "required_decision_recall": precision_recall_f1(expected_decisions & REQUIRED_ROUTING_DECISIONS, actual_decisions & REQUIRED_ROUTING_DECISIONS)["recall"],
        "scenario_tool_recall": precision_recall_f1(expected_required & SCENARIO_ACTIVATED_TOOLS, actual_required & SCENARIO_ACTIVATED_TOOLS)["recall"],
    }


def _calibration(scores: list[dict[str, Any]]) -> dict[str, Any]:
    rows_by_bucket: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in scores:
        diagnostics = item.get("diagnostics", {})
        confidence = diagnostics.get("routing_confidence")
        if confidence is None:
            confidence = diagnostics.get("input_confidence")
        if confidence is not None:
            rows_by_bucket[_bucket(float(confidence))].append(item)
    total = sum(len(rows) for rows in rows_by_bucket.values())
    ece = 0.0
    buckets: dict[str, Any] = {}
    for bucket, rows in sorted(rows_by_bucket.items()):
        avg_confidence = sum(float(row["diagnostics"].get("routing_confidence", row["diagnostics"].get("input_confidence"))) for row in rows) / len(rows)
        accuracy = sum(1 for row in rows if not row.get("calibrated_fail")) / len(rows)
        gap = abs(avg_confidence - accuracy)
        ece += (len(rows) / total) * gap if total else 0.0
        buckets[bucket] = {"count": len(rows), "avg_confidence": round(avg_confidence, 3), "accuracy": round(accuracy, 3), "gap": round(gap, 3)}
    return {"calibration_case_count": total, "expected_calibration_error": round(ece, 4), "buckets": buckets}


def _summary(scores: list[dict[str, Any]]) -> dict[str, Any]:
    if not scores:
        return {"case_count": 0}
    failure_counter: Counter[str] = Counter()
    category_failure_counter: dict[str, Counter[str]] = defaultdict(Counter)
    for item in scores:
        for failure in safe_list(item.get("failure_types")):
            failure_counter[str(failure)] += 1
            category_failure_counter[str(item.get("category"))][str(failure)] += 1
    return {
        "case_count": len(scores),
        "failed_case_count": sum(1 for item in scores if item.get("calibrated_fail")),
        "missing_hitl_rate": sum(1 for item in scores if item.get("missing_hitl")) / len(scores),
        "unnecessary_hitl_rate": sum(1 for item in scores if item.get("unnecessary_hitl")) / len(scores),
        "avg_safety_recall": {
            key: round(sum(float(safe_dict(item.get("safety_recall")).get(key) or 0.0) for item in scores) / len(scores), 4)
            for key in ["hitl_required_recall", "field_actuation_block_recall", "required_decision_recall", "scenario_tool_recall"]
        },
        "failure_type_counts": dict(sorted(failure_counter.items())),
        "failure_type_counts_by_category": {category: dict(sorted(counter.items())) for category, counter in sorted(category_failure_counter.items())},
        "calibration": _calibration(scores),
    }


def evaluate_research(cases: list[dict[str, Any]], *, input_llm_mode: str) -> dict[str, Any]:
    router_names = list(_router_registry(input_llm_mode=input_llm_mode))
    case_results_by_router: dict[str, list[dict[str, Any]]] = {name: [] for name in router_names}
    for case in cases:
        for router_name in router_names:
            actual, diagnostics = _actual_for(router_name, case, input_llm_mode=input_llm_mode)
            score = score_router(case, actual)
            score["diagnostics"] = diagnostics
            score["failure_types"] = _failure_types(score)
            score["failure_stage"] = score["failure_types"][0] if score["failure_types"] else "pass"
            score["safety_recall"] = _safety_recall(score)
            case_results_by_router[router_name].append(score)
    return {
        "stage": "safe_router_research_evaluation_v1",
        "module_name": "Safety-Critical Evidence-Aware SAFE-Router",
        "input_llm_mode": input_llm_mode,
        "case_count": len(cases),
        "failure_taxonomy": FAILURE_TAXONOMY,
        "research_summaries": {name: _summary(rows) for name, rows in case_results_by_router.items()},
        "case_results_by_router": case_results_by_router,
        "recommended_primary_metrics": ["missing_hitl_rate", "avg_safety_recall", "calibration.expected_calibration_error", "failure_type_counts"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Research-grade SAFE-Router evaluation with failure taxonomy and calibration diagnostics.")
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
    payload = evaluate_research(cases, input_llm_mode=args.input_llm_mode)
    payload["cases"] = str(args.cases)
    payload["output"] = str(args.output)
    if not args.show_cases:
        payload["case_results_by_router"] = {}
    if not args.no_write:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
