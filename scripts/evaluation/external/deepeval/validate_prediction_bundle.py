#!/usr/bin/env python3
"""Validate a FrozenPredictionBundle and re-check SHA at start and end."""

from __future__ import annotations

import sys
from pathlib import Path as _Path

_REPO_ROOT = _Path(__file__).resolve().parents[4]
_SRC_ROOT = _REPO_ROOT / "src"
for _candidate in (_REPO_ROOT, _SRC_ROOT):
    _text = str(_candidate)
    if _text not in sys.path:
        sys.path.insert(0, _text)

import argparse
import json
from pathlib import Path

from scripts.evaluation.external.deepeval._bootstrap import REPO_ROOT  # noqa: F401
from scripts.evaluation.external.deepeval._isolation import refuse_forbidden_imports

from fire_agent_demo.shared.evaluation_contracts import (
    load_bundle,
    sha256_file,
    validate_bundle,
    verify_file_sha256,
)


def validate_prediction_bundle(
    *,
    bundle: str | Path,
    predictions: str | Path | None = None,
    cases: str | Path | None = None,
) -> dict:
    refuse_forbidden_imports()
    bundle_path = Path(bundle)
    start_sha = sha256_file(bundle_path)
    payload = load_bundle(
        bundle_path,
        expected_predictions_path=predictions,
        cases_path=cases,
    )
    validated = validate_bundle(
        payload,
        expected_predictions_path=predictions,
        cases_path=cases,
    )
    end_sha = sha256_file(bundle_path)
    if start_sha != end_sha:
        raise RuntimeError("frozen prediction bundle changed during validation")
    verify_file_sha256(bundle_path, start_sha)
    if predictions is not None:
        verify_file_sha256(predictions, validated["predictions_sha256"])
    return {
        "schema_version": "external-bundle-validation-v1",
        "bundle_path": bundle_path.as_posix(),
        "bundle_sha256_start": start_sha,
        "bundle_sha256_end": end_sha,
        "predictions_sha256": validated["predictions_sha256"],
        "case_ids": list(validated["case_ids"]),
        "models": list(validated["models"]),
        "variants": list(validated["variants"]),
        "real_world_execution_allowed": validated["real_world_execution_allowed"],
        "allow_persist": validated["allow_persist"],
        "valid": True,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True)
    parser.add_argument("--predictions")
    parser.add_argument("--cases")
    parser.add_argument("--output")
    args = parser.parse_args(argv)
    report = validate_prediction_bundle(
        bundle=args.bundle,
        predictions=args.predictions,
        cases=args.cases,
    )
    text = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.output:
        path = Path(args.output)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
