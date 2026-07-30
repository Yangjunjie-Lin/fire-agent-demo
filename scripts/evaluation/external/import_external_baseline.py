#!/usr/bin/env python3
"""Import JSONL, JSON-array, or CSV baseline output without reading Gold."""

from __future__ import annotations

import argparse
from pathlib import Path

from _bootstrap import REPO_ROOT

from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.adapter import import_external_baseline
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.io import read_jsonl, write_json, write_jsonl


def _case_ids(paths: list[Path]) -> set[str]:
    selected = paths or sorted((REPO_ROOT / "benchmarks/fireagent_bench_v1/cases").glob("*.jsonl"))
    return {str(row["case_id"]) for path in selected for row in read_jsonl(path)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--system-name", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cases", type=Path, action="append", default=[])
    parser.add_argument("--case-id-field", default="case_id")
    parser.add_argument("--output-field", default="actual_output")
    parser.add_argument("--retrieval-context-field", default="retrieval_context")
    parser.add_argument("--structured-prediction-field", default="structured_prediction")
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()
    predictions, report = import_external_baseline(
        args.input,
        system_name=args.system_name,
        known_case_ids=_case_ids(args.cases),
        case_id_field=args.case_id_field,
        output_field=args.output_field,
        retrieval_context_field=args.retrieval_context_field or None,
        structured_prediction_field=args.structured_prediction_field or None,
        max_contexts=args.top_k,
    )
    write_jsonl(args.output, predictions)
    report_path = args.output.with_suffix(args.output.suffix + ".import_report.json")
    write_json(report_path, report.to_dict())
    print(
        f"Imported {report.imported_count}; missing={len(report.missing_case_ids)} "
        f"extra={len(report.extra_case_ids)} output={args.output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
