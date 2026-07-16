#!/usr/bin/env python3
"""Validate external predictions and their case coverage."""

from __future__ import annotations

import argparse
from pathlib import Path

from _bootstrap import REPO_ROOT  # noqa: F401

from fire_agent_demo.evaluation.external.deepeval_v1.contracts import validate_prediction_set
from fire_agent_demo.evaluation.external.deepeval_v1.io import read_json, read_jsonl


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    args = parser.parse_args()
    cases = read_jsonl(args.cases)
    case_ids = {str(row["case_id"]) for row in cases}
    predictions = validate_prediction_set(read_jsonl(args.predictions), known_case_ids=case_ids)
    try:
        import jsonschema

        schema = read_json(REPO_ROOT / "schemas/deepeval_external_v1/external_prediction.schema.json")
        for prediction in predictions:
            jsonschema.validate(prediction, schema)
    except ImportError:
        pass
    prediction_ids = {str(row["case_id"]) for row in predictions}
    missing = sorted(case_ids - prediction_ids)
    if missing:
        raise SystemExit(f"ERROR: missing {len(missing)} cases: {', '.join(missing[:20])}")
    print(f"Valid external predictions: {len(predictions)} cases")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
