#!/usr/bin/env python3
"""Validate canonical Internal System Evaluation outputs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import pandas as pd

from fire_agent_demo.shared.evaluation_primitives import write_json

FORBIDDEN_FILES = frozenset({
    "external_judge_metrics.csv",
    "deepeval_metrics.csv",
})
FORBIDDEN_COLUMNS = frozenset({
    "deepeval_score",
    "judge_pass_rate",
    "judge_error_count",
    "judge_score",
    "judge_pass",
})


def validate_internal_outputs(root: str | Path) -> dict[str, Any]:
    output_root = Path(root)
    tables = output_root / "tables"
    required = (
        tables / "internal_per_case_metrics.csv",
        tables / "internal_model_variant_summary.csv",
        tables / "internal_metric_summary.csv",
        tables / "internal_failure_analysis.csv",
        tables / "internal_pairwise_statistics.csv",
    )
    missing = [path.as_posix() for path in required if not path.is_file()]
    prohibited_files = [
        path.as_posix()
        for path in output_root.rglob("*.csv")
        if path.name in FORBIDDEN_FILES
    ]
    forbidden_columns: dict[str, list[str]] = {}
    row_count = 0
    for path in output_root.rglob("*.csv"):
        if path.name in FORBIDDEN_FILES:
            continue
        frame = pd.read_csv(path)
        hits = sorted(set(frame.columns) & FORBIDDEN_COLUMNS)
        if hits:
            forbidden_columns[path.as_posix()] = hits
        if path.name == "internal_per_case_metrics.csv":
            row_count = len(frame)
    report = {
        "schema_version": "internal-output-validation-v1",
        "root": output_root.as_posix(),
        "missing_required_file_count": len(missing),
        "missing_required_files": missing,
        "prohibited_file_count": len(prohibited_files),
        "prohibited_files": prohibited_files,
        "forbidden_column_count": sum(len(items) for items in forbidden_columns.values()),
        "internal_metric_column_count": sum(len(items) for items in forbidden_columns.values()),
        "forbidden_columns": forbidden_columns,
        "row_count": row_count,
        "valid": not missing and not prohibited_files and not forbidden_columns,
    }
    write_json(output_root / "manifests" / "internal_output_validation.json", report)
    if not report["valid"]:
        raise ValueError(json.dumps(report, sort_keys=True))
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True)
    args = parser.parse_args(argv)
    print(json.dumps(validate_internal_outputs(args.root), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
