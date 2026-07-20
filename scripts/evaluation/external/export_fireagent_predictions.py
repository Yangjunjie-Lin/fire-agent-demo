#!/usr/bin/env python3
"""Convert completed FireAgent predictions to the external prediction contract."""

from __future__ import annotations

import argparse
from pathlib import Path

from _bootstrap import REPO_ROOT  # noqa: F401

from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.adapter import adapt_fireagent_prediction
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.contracts import validate_prediction_set
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.io import (
    read_jsonl,
    read_records,
    sha256_file,
    write_jsonl,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--system-name")
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()
    case_ids = {str(row["case_id"]) for row in read_jsonl(args.cases)}
    source_sha = sha256_file(args.predictions)
    output = []
    for row in read_records(args.predictions):
        adapted = adapt_fireagent_prediction(
            row, max_contexts=args.top_k, system_name=args.system_name
        )
        if adapted["case_id"] not in case_ids:
            raise SystemExit(f"ERROR: unknown case_id: {adapted['case_id']}")
        adapted["source_artifacts"]["prediction_path"] = args.predictions.as_posix()
        adapted["source_artifacts"]["prediction_sha256"] = source_sha
        output.append(adapted)
    validate_prediction_set(output, known_case_ids=case_ids)
    write_jsonl(args.output, output)
    print(f"Exported {len(output)} predictions to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
