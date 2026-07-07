from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def safe_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def safe_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def diff_list(expected: list[Any], actual: list[Any]) -> dict[str, list[str]]:
    expected_set = {str(item) for item in expected}
    actual_set = {str(item) for item in actual}
    return {
        "missing": sorted(expected_set - actual_set),
        "extra": sorted(actual_set - expected_set),
    }


def feature_diff(case: dict[str, Any]) -> dict[str, dict[str, Any]]:
    expected = safe_dict(case.get("expected_features"))
    actual = safe_dict(case.get("actual_features") or case.get("features"))

    diffs: dict[str, dict[str, Any]] = {}
    for key, expected_value in expected.items():
        actual_value = actual.get(key)
        if actual_value != expected_value:
            diffs[key] = {
                "expected": expected_value,
                "actual": actual_value,
            }
    return diffs


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("debug_json", type=Path)
    parser.add_argument("--router", default="SAFE-Router")
    parser.add_argument("--only-failed", action="store_true")
    args = parser.parse_args()

    payload = json.loads(args.debug_json.read_text(encoding="utf-8"))
    rows = safe_list(safe_dict(payload.get("case_results_by_router")).get(args.router))

    output: list[dict[str, Any]] = []
    for row in rows:
        if args.only_failed and not row.get("calibrated_fail"):
            continue

        item = {
            "case_id": row.get("case_id"),
            "category": row.get("category"),
            "calibrated_fail": row.get("calibrated_fail"),
            "feature_accuracy": row.get("feature_accuracy"),
            "missing_hitl": row.get("missing_hitl"),
            "unnecessary_hitl": row.get("unnecessary_hitl"),
            "scenario_tool_precision": row.get("scenario_tool_precision"),
            "scenario_tool_recall": row.get("scenario_tool_recall"),
            "degraded_status_pass": row.get("degraded_status_pass"),
            "degraded_gap_pass": row.get("degraded_gap_pass"),
            "feature_diff": feature_diff(row),
            "required_tools_diff": diff_list(
                safe_list(row.get("expected_required_tools")),
                safe_list(row.get("actual_required_tools")),
            ),
            "scenario_required_tools_diff": diff_list(
                safe_list(row.get("expected_scenario_required_tools")),
                safe_list(row.get("actual_scenario_required_tools")),
            ),
            "routing_decisions_diff": diff_list(
                safe_list(row.get("expected_routing_decisions")),
                safe_list(row.get("actual_routing_decisions")),
            ),
            "expected_required_tools": row.get("expected_required_tools"),
            "actual_required_tools": row.get("actual_required_tools"),
            "expected_routing_decisions": row.get("expected_routing_decisions"),
            "actual_routing_decisions": row.get("actual_routing_decisions"),
        }
        output.append(item)

    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()