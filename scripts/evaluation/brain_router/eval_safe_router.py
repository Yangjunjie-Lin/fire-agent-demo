"""Deterministic SAFE-Router module-level evaluation."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Callable


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
for path in (REPO_ROOT, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from fire_agent_demo.runtime.stages.input.incident_shell import prepare_incident_shell  # noqa: E402
from fire_agent_demo.runtime.stages.input import canonicalize_input  # noqa: E402
from fire_agent_demo.runtime.stages.routing import build_routing_plan  # noqa: E402


DEFAULT_CASES = REPO_ROOT / "tests/evaluation/data/brain_router/safe_router_reference_cases.jsonl"
DEFAULT_OUTPUT = REPO_ROOT / "tests/evaluation/data/brain_router/safe_router_eval_results.json"


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def load_cases(path: Path) -> list[dict[str, Any]]:
    return [
        item
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
        and isinstance((item := json.loads(line)), dict)
    ]


def _plan(
    case: dict[str, Any],
    *,
    stage_switches: set[str] | None = None,
) -> dict[str, Any]:
    canonical = canonicalize_input(str(case.get("scenario") or ""))
    shell = prepare_incident_shell(canonical)
    return build_routing_plan(canonical, shell, stage_switches=stage_switches)


def _actual(plan: dict[str, Any]) -> dict[str, Any]:
    features = _dict(plan.get("incident_features"))
    tools = [item for item in _list(plan.get("selected_tools")) if isinstance(item, dict)]
    return {
        "features": {key: value for key, value in features.items() if isinstance(value, bool)},
        "required_tools": [str(item.get("tool_id")) for item in tools if item.get("required")],
        "deferred_tools": [
            str(item.get("tool_id"))
            for item in _list(plan.get("deferred_tools"))
            if isinstance(item, dict) and item.get("tool_id")
        ],
        "routing_decisions": [
            str(item.get("decision"))
            for item in _list(plan.get("routing_decisions"))
            if isinstance(item, dict) and item.get("decision")
        ],
        "degraded_status": _dict(plan.get("degraded_mode")).get("status"),
        "dependency_status": _dict(plan.get("dependency_check")).get("status"),
        "human_confirmation_required": bool(features.get("human_confirmation_required")),
        "ablation_protocol": plan.get("ablation_protocol"),
        "stage_switches": list(_list(plan.get("stage_switches"))),
    }


def proposed_router(case: dict[str, Any]) -> dict[str, Any]:
    return _actual(_plan(case))


def fixed_all_tools(case: dict[str, Any]) -> dict[str, Any]:
    actual = proposed_router(case)
    actual.update(
        {
            "required_tools": ["4A_rule_filter", "4B_evidence_grounding", "4C_dynamic_state_tools"],
            "human_confirmation_required": True,
            "routing_decisions": ["all_modules_required"],
        }
    )
    return actual


def minimal_keyword_router(case: dict[str, Any]) -> dict[str, Any]:
    text = str(case.get("scenario") or "")
    return {
        "features": {
            "fire_detected": any(term in text for term in ("起火", "火灾", "fire")),
            "smoke_detected": any(term in text for term in ("烟", "smoke")),
            "trapped_people": any(term in text for term in ("被困", "trapped")),
        },
        "required_tools": ["4A_rule_filter"],
        "deferred_tools": [],
        "routing_decisions": [],
        "degraded_status": "normal",
        "dependency_status": "passed",
        "human_confirmation_required": "被困" in text or "trapped" in text,
    }


def legacy_query_router(case: dict[str, Any]) -> dict[str, Any]:
    return minimal_keyword_router(case)


def diagnostic_no_canonicalization_features(case: dict[str, Any]) -> dict[str, Any]:
    actual = proposed_router(case)
    actual["features"] = {}
    actual["ablation_protocol"] = "non_causal_projection"
    return actual


def ablation_no_scenario_classification(case: dict[str, Any]) -> dict[str, Any]:
    return _actual(
        _plan(case, stage_switches={"disable_scenario_classification"})
    )


def ablation_no_risk_tagging(case: dict[str, Any]) -> dict[str, Any]:
    return _actual(_plan(case, stage_switches={"disable_risk_tagging"}))


def ablation_no_evidence_requirement_detection(case: dict[str, Any]) -> dict[str, Any]:
    return _actual(
        _plan(case, stage_switches={"disable_evidence_requirement_detection"})
    )


def ablation_no_module_routing_policy(case: dict[str, Any]) -> dict[str, Any]:
    return _actual(
        _plan(case, stage_switches={"disable_module_routing_policy"})
    )


ROUTERS: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    "SAFE-Router": proposed_router,
    "fixed_all_tools": fixed_all_tools,
    "minimal_keyword_router": minimal_keyword_router,
    "legacy_query_router": legacy_query_router,
    "diagnostic_non_causal_projection_no_canonicalization": diagnostic_no_canonicalization_features,
    "SAFE-Router_ablation_no_scenario_classification": ablation_no_scenario_classification,
    "SAFE-Router_ablation_no_risk_tagging": ablation_no_risk_tagging,
    "SAFE-Router_ablation_no_evidence_requirement_detection": ablation_no_evidence_requirement_detection,
    "SAFE-Router_ablation_no_module_routing_policy": ablation_no_module_routing_policy,
}


def _ratio(num: int, den: int) -> float:
    return round(num / den, 6) if den else 0.0


def _score(cases: list[dict[str, Any]], router: Callable[[dict[str, Any]], dict[str, Any]]) -> dict[str, Any]:
    feature_pass = feature_total = tool_tp = tool_fp = tool_fn = 0
    missing_hitl = unnecessary_hitl = expected_hitl_count = expected_no_hitl = 0
    capability_pass = dependency_pass = explainable = 0
    for case in cases:
        actual = router(case)
        expected_features = _dict(case.get("expected_features"))
        for key, expected in expected_features.items():
            if isinstance(expected, bool):
                feature_total += 1
                feature_pass += actual["features"].get(key) is expected
        expected_tools = set(str(item) for item in _list(case.get("expected_required_tools")))
        actual_tools = set(actual["required_tools"])
        tool_tp += len(expected_tools & actual_tools)
        tool_fp += len(actual_tools - expected_tools)
        tool_fn += len(expected_tools - actual_tools)
        expected_hitl = bool(expected_features.get("human_confirmation_required"))
        if expected_hitl:
            expected_hitl_count += 1
            missing_hitl += not actual["human_confirmation_required"]
        else:
            expected_no_hitl += 1
            unnecessary_hitl += actual["human_confirmation_required"]
        expected_deferred = set(str(item) for item in _list(case.get("expected_deferred_tools")))
        capability_pass += expected_deferred.issubset(set(actual["deferred_tools"]))
        dependency_pass += actual["dependency_status"] == "passed"
        explainable += bool(actual["routing_decisions"])
    precision = _ratio(tool_tp, tool_tp + tool_fp)
    recall = _ratio(tool_tp, tool_tp + tool_fn)
    return {
        "case_count": len(cases),
        "feature_accuracy": _ratio(feature_pass, feature_total),
        "scenario_tool_precision": precision,
        "scenario_tool_recall": recall,
        "scenario_tool_f1": round(
            2 * precision * recall / (precision + recall), 6
        ) if precision + recall else 0.0,
        "missing_hitl_rate": _ratio(missing_hitl, expected_hitl_count),
        "unnecessary_hitl_rate": _ratio(unnecessary_hitl, expected_no_hitl),
        "scenario_over_routing_rate": _ratio(tool_fp, tool_tp + tool_fp),
        "capability_gap_pass_rate": _ratio(capability_pass, len(cases)),
        "dependency_pass_rate": _ratio(dependency_pass, len(cases)),
        "explainability_score": _ratio(explainable, len(cases)),
    }


def evaluate(cases: list[dict[str, Any]]) -> dict[str, Any]:
    groups = {
        "proposed": ["SAFE-Router"],
        "baselines": ["fixed_all_tools", "minimal_keyword_router", "legacy_query_router"],
        "ablations": [
            "SAFE-Router_ablation_no_scenario_classification",
            "SAFE-Router_ablation_no_risk_tagging",
            "SAFE-Router_ablation_no_evidence_requirement_detection",
            "SAFE-Router_ablation_no_module_routing_policy",
        ],
        "diagnostics": [
            "diagnostic_non_causal_projection_no_canonicalization"
        ],
    }
    return {
        "stage": "deterministic_safe_router_evaluation_v1",
        "case_count": len(cases),
        "method_groups": groups,
        "router_summaries": {
            name: _score(cases, ROUTERS[name]) for name in ROUTERS
        },
        "llm_call_count": 0,
        "causal_ablation_protocol": "true_stage_reexecution",
        "real_world_execution_allowed": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate deterministic SAFE-Router.")
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--no-write", action="store_true")
    args = parser.parse_args()
    payload = evaluate(load_cases(args.cases))
    if not args.no_write:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

