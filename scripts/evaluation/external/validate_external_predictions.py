#!/usr/bin/env python3
"""Validate external predictions and their case coverage."""

from __future__ import annotations

import argparse
from pathlib import Path

from _bootstrap import REPO_ROOT  # noqa: F401

from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.contracts import validate_prediction_set
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.io import read_json, read_jsonl
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.schema_validation import (
    ExternalEvaluationContractValidator,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--require-complete", action="store_true")
    args = parser.parse_args()
    cases = read_jsonl(args.cases)
    case_ids = {str(row["case_id"]) for row in cases}
    predictions = validate_prediction_set(read_jsonl(args.predictions), known_case_ids=case_ids)
    ExternalEvaluationContractValidator().validate_external_predictions(predictions)
    prediction_ids = {str(row["case_id"]) for row in predictions}
    missing = sorted(case_ids - prediction_ids)
    if missing and args.require_complete:
        raise SystemExit(f"ERROR: missing {len(missing)} cases: {', '.join(missing[:20])}")
    print(f"Valid external predictions: {len(predictions)} cases; missing={len(missing)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
