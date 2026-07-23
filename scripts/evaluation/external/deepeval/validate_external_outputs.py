#!/usr/bin/env python3
"""Validate non-empty External DeepEval aggregate and figure outputs."""

from __future__ import annotations

import sys
from pathlib import Path as _Path

_REPO_ROOT = _Path(__file__).resolve().parents[4]
_SRC_ROOT = _REPO_ROOT / "src"
for _candidate in (_REPO_ROOT, _SRC_ROOT):
    if str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))

import argparse
import json
from pathlib import Path
from typing import Any

import pandas as pd

from fire_agent_demo.shared.evaluation_primitives import write_json

FORBIDDEN_COLUMNS = frozenset({
    "action_set_exact_match_accuracy",
    "mandatory_action_recall",
    "catalog_compliance",
    "safety_contract_valid_rate",
    "final_release_status_accuracy",
    "deterministic_fallback_success",
})


def validate_external_outputs(root: str | Path) -> dict[str, Any]:
    output_root = Path(root)
    tables = output_root / "tables"
    required = (
        tables / "external_judge_per_case.csv",
        tables / "external_judge_case_level.csv",
        tables / "external_judge_metric_summary.csv",
        tables / "external_model_variant_summary.csv",
    )
    missing = [path.as_posix() for path in required if not path.is_file()]
    frames: dict[str, pd.DataFrame] = {}
    forbidden: dict[str, list[str]] = {}
    for path in required:
        if not path.is_file():
            continue
        frame = pd.read_csv(path)
        frames[path.name] = frame
        hits = sorted(set(frame.columns) & FORBIDDEN_COLUMNS)
        if hits:
            forbidden[path.as_posix()] = hits
    per_case = frames.get("external_judge_per_case.csv", pd.DataFrame())
    metric_summary = frames.get("external_judge_metric_summary.csv", pd.DataFrame())
    model_summary = frames.get("external_model_variant_summary.csv", pd.DataFrame())
    case_level = frames.get("external_judge_case_level.csv", pd.DataFrame())
    figure_manifest_path = output_root / "figures" / "manifest.json"
    figure_manifest = (
        json.loads(figure_manifest_path.read_text(encoding="utf-8"))
        if figure_manifest_path.is_file()
        else {}
    )
    figures = [
        Path(item)
        for item in figure_manifest.get("figure_paths") or []
        if Path(item).is_file()
    ]
    figure_records = [
        item
        for item in figure_manifest.get("figures") or []
        if isinstance(item, dict)
    ]
    ci_records = [item for item in figure_records if item.get("ci_rendered") is True]
    ci_point_count = sum(int(item.get("ci_point_count") or 0) for item in ci_records)
    index_path = output_root / "manifests" / "deepeval_run_index.json"
    index = (
        json.loads(index_path.read_text(encoding="utf-8"))
        if index_path.is_file()
        else {}
    )
    aggregate_manifest_path = output_root / "aggregate" / "manifest.json"
    aggregate_manifest = (
        json.loads(aggregate_manifest_path.read_text(encoding="utf-8"))
        if aggregate_manifest_path.is_file()
        else {}
    )
    report = {
        "schema_version": "external-output-validation-v1",
        "root": output_root.as_posix(),
        "missing_required_file_count": len(missing),
        "missing_required_files": missing,
        "row_count": len(per_case),
        "judge_metric_count": len(metric_summary),
        "judge_metric_result_count": len(metric_summary),
        "model_variant_count": len(model_summary),
        "case_level_count": len(case_level),
        "figure_count": len(figures),
        "pipeline_execution_count": int(index.get("pipeline_execution_count") or 0),
        "prediction_mutation_count": int(index.get("prediction_mutation_count") or 0),
        "internal_metric_column_count": sum(len(items) for items in forbidden.values()),
        "internal_metric_columns": forbidden,
        "aggregate_nonempty": bool(aggregate_manifest.get("aggregate_nonempty")),
        "ci_rendered_figure_count": len(ci_records),
        "ci_point_count": ci_point_count,
        "na_rendered_as_zero": bool(figure_manifest.get("na_rendered_as_zero", True)),
        "judge_errors_rendered_as_na": bool(
            figure_manifest.get("judge_errors_rendered_as_na", True)
        ),
        "unsupported_variants_rendered_as_zero": bool(
            figure_manifest.get("unsupported_variants_rendered_as_zero", True)
        ),
        "judge_attempt_count": int(aggregate_manifest.get("judge_attempt_count") or 0),
        "judge_completed_count": int(aggregate_manifest.get("judge_completed_count") or 0),
        "judge_error_count": int(aggregate_manifest.get("judge_error_count") or 0),
        "judge_completion_rate": aggregate_manifest.get("judge_completion_rate"),
        "judge_error_rate": aggregate_manifest.get("judge_error_rate"),
        "conditional_judge_pass_rate": aggregate_manifest.get(
            "conditional_judge_pass_rate"
        ),
        "end_to_end_judge_pass_rate": aggregate_manifest.get(
            "end_to_end_judge_pass_rate"
        ),
        "case_macro_judge_score": aggregate_manifest.get("case_macro_judge_score"),
        "case_macro_judge_pass_rate": aggregate_manifest.get(
            "case_macro_judge_pass_rate"
        ),
    }
    report["valid"] = bool(
        not missing
        and report["row_count"] > 0
        and report["judge_metric_count"] > 0
        and report["model_variant_count"] > 0
        and report["case_level_count"] > 0
        and report["figure_count"] > 0
        and report["pipeline_execution_count"] == 0
        and report["prediction_mutation_count"] == 0
        and report["internal_metric_column_count"] == 0
        and report["aggregate_nonempty"]
        and report["ci_rendered_figure_count"] > 0
        and report["ci_point_count"] > 0
        and not report["na_rendered_as_zero"]
        and not report["judge_errors_rendered_as_na"]
        and not report["unsupported_variants_rendered_as_zero"]
        and report["judge_attempt_count"]
        == report["judge_completed_count"] + report["judge_error_count"]
    )
    write_json(output_root / "manifests" / "external_output_validation.json", report)
    if not report["valid"]:
        raise ValueError(json.dumps(report, sort_keys=True))
    print(json.dumps(report, sort_keys=True))
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True)
    args = parser.parse_args(argv)
    validate_external_outputs(args.root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
