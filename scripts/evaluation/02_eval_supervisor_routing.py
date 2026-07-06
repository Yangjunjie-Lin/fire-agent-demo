from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src"
DEFAULT_CASES = REPO_ROOT / "data" / "examples" / "supervisor_routing_cases.jsonl"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.agent.behavior import run_behavior_demo
from fire_agent_demo.agent.supervisor import run_supervisor_agent


def safe_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def safe_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def load_cases(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as file:
        for line in file:
            line = line.strip()
            if not line:
                continue
            item = json.loads(line)
            if isinstance(item, dict):
                rows.append(item)
    return rows


def tool_maps(plan: dict[str, Any]) -> tuple[set[str], set[str], set[str]]:
    required: set[str] = set()
    optional: set[str] = set()
    selected: set[str] = set()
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


def routing_decisions(plan: dict[str, Any]) -> set[str]:
    decisions: set[str] = set()
    for item in safe_list(plan.get("routing_decisions")):
        if isinstance(item, dict) and item.get("decision") is not None:
            decisions.add(str(item.get("decision")))
    return decisions


def deferred_tools(plan: dict[str, Any]) -> set[str]:
    result: set[str] = set()
    for item in safe_list(plan.get("deferred_tools")):
        if isinstance(item, dict) and item.get("tool_id") is not None:
            result.add(str(item.get("tool_id")))
    return result


def score_case(case: dict[str, Any]) -> dict[str, Any]:
    scenario = str(case.get("scenario") or "")
    behavior = run_behavior_demo(scenario)
    plan = run_supervisor_agent(scenario, behavior)
    features = safe_dict(plan.get("incident_features"))
    selected, required, optional = tool_maps(plan)
    actual_decisions = routing_decisions(plan)
    actual_deferred = deferred_tools(plan)
    dependency_status = safe_dict(plan.get("dependency_check")).get("status")

    expected_features = safe_dict(case.get("expected_features"))
    expected_required = set(str(item) for item in safe_list(case.get("expected_required_tools")))
    expected_deferred = set(str(item) for item in safe_list(case.get("expected_deferred_tools")))
    expected_decisions = set(str(item) for item in safe_list(case.get("expected_routing_decisions")))
    expected_dependency_status = case.get("expected_dependency_status")

    feature_total = len(expected_features)
    feature_correct = sum(1 for key, expected in expected_features.items() if features.get(key) == expected)

    required_missing = sorted(expected_required - required)
    required_extra = sorted(required - expected_required)
    deferred_missing = sorted(expected_deferred - actual_deferred)
    decision_missing = sorted(expected_decisions - actual_decisions)

    selected_explainable = 0
    for tool in safe_list(plan.get("selected_tools")):
        if isinstance(tool, dict) and tool.get("reason"):
            selected_explainable += 1
    selected_count = len(safe_list(plan.get("selected_tools")))

    return {
        "case_id": case.get("case_id"),
        "category": case.get("category"),
        "feature_total": feature_total,
        "feature_correct": feature_correct,
        "feature_accuracy": feature_correct / feature_total if feature_total else 1.0,
        "expected_required_count": len(expected_required),
        "required_hit_count": len(expected_required & required),
        "required_tool_recall": len(expected_required & required) / len(expected_required) if expected_required else 1.0,
        "required_missing": required_missing,
        "required_extra": required_extra,
        "deferred_tool_recall": len(expected_deferred & actual_deferred) / len(expected_deferred) if expected_deferred else 1.0,
        "deferred_missing": deferred_missing,
        "routing_decision_recall": len(expected_decisions & actual_decisions) / len(expected_decisions) if expected_decisions else 1.0,
        "decision_missing": decision_missing,
        "dependency_status": dependency_status,
        "dependency_expected": expected_dependency_status,
        "dependency_pass": dependency_status == expected_dependency_status,
        "explainability_score": selected_explainable / selected_count if selected_count else 1.0,
        "degraded_status": safe_dict(plan.get("degraded_mode")).get("status"),
        "actual_required_tools": sorted(required),
        "actual_optional_tools": sorted(optional),
        "actual_deferred_tools": sorted(actual_deferred),
        "actual_decisions": sorted(actual_decisions),
    }


def summarize(results: list[dict[str, Any]]) -> dict[str, Any]:
    if not results:
        return {"case_count": 0}

    def avg(key: str) -> float:
        return sum(float(item.get(key) or 0.0) for item in results) / len(results)

    return {
        "case_count": len(results),
        "feature_accuracy": avg("feature_accuracy"),
        "required_tool_recall": avg("required_tool_recall"),
        "deferred_tool_recall": avg("deferred_tool_recall"),
        "routing_decision_recall": avg("routing_decision_recall"),
        "dependency_pass_rate": sum(1 for item in results if item.get("dependency_pass")) / len(results),
        "explainability_score": avg("explainability_score"),
        "failed_cases": [
            item.get("case_id")
            for item in results
            if item.get("feature_accuracy", 0) < 1
            or item.get("required_tool_recall", 0) < 1
            or item.get("deferred_tool_recall", 0) < 1
            or item.get("routing_decision_recall", 0) < 1
            or not item.get("dependency_pass")
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate Supervisor Agent Brain routing against human reference cases.")
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--show-cases", action="store_true")
    args = parser.parse_args()

    cases = load_cases(args.cases)
    results = [score_case(case) for case in cases]
    payload = {
        "stage": "supervisor_routing_evaluation_v1",
        "cases": str(args.cases.relative_to(REPO_ROOT) if args.cases.is_relative_to(REPO_ROOT) else args.cases),
        "summary": summarize(results),
        "case_results": results if args.show_cases else [],
        "reference_grounding": {
            "human_reference_cases": str(args.cases),
            "metrics": [
                "feature_accuracy",
                "required_tool_recall",
                "deferred_tool_recall",
                "routing_decision_recall",
                "dependency_pass_rate",
                "explainability_score",
            ],
        },
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
