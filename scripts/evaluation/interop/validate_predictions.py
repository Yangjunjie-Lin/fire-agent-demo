#!/usr/bin/env python3
"""Validate firebench-interop-v1 prediction JSONL against schema and expected cases."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
SCHEMA_DIR = REPO_ROOT / "schemas" / "firebench_interop_v1"
DEFAULT_SCHEMA = SCHEMA_DIR / "prediction_schema.json"


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            item = json.loads(line)
            if not isinstance(item, dict):
                raise ValueError(f"{path}:{line_number} is not a JSON object")
            records.append(item)
    return records


def load_predictions(path: Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        return []
    if path.suffix.lower() == ".jsonl":
        return read_jsonl(path)
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return read_jsonl(path)
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict) and isinstance(payload.get("predictions"), list):
        return [item for item in payload["predictions"] if isinstance(item, dict)]
    raise ValueError("predictions must be JSONL, array, or wrapped predictions object")


def validate_predictions(
    *,
    predictions_path: Path,
    schema_path: Path,
    expected_cases_path: Path | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    try:
        records = load_predictions(predictions_path)
    except Exception as exc:  # noqa: BLE001
        return {
            "valid": False,
            "prediction_count": 0,
            "errors": [f"failed to load predictions: {exc}"],
        }

    try:
        from jsonschema import Draft202012Validator
    except ImportError:
        Draft202012Validator = None  # type: ignore

    schema = read_json(schema_path)
    validator = Draft202012Validator(schema) if Draft202012Validator else None

    case_ids: list[str] = []
    for index, record in enumerate(records):
        case_id = str(record.get("case_id") or f"__index_{index}__")
        case_ids.append(case_id)
        if validator is not None:
            for err in validator.iter_errors(record):
                errors.append(f"{case_id}: {list(err.absolute_path)}: {err.message}")
        else:
            for field in (
                "schema_version",
                "case_id",
                "method_id",
                "prediction",
                "runtime",
                "provenance",
                "method_metadata",
            ):
                if field not in record:
                    errors.append(f"{case_id}: missing {field}")
        final = (
            (record.get("prediction") or {}).get("final_response")
            if isinstance(record.get("prediction"), dict)
            else None
        )
        if isinstance(final, dict) and final.get("real_world_execution_allowed") is not False:
            errors.append(f"{case_id}: real_world_execution_allowed must be false")

    if len(case_ids) != len(set(case_ids)):
        errors.append("duplicate prediction case_id values")

    expected_ids: list[str] = []
    if expected_cases_path is not None:
        expected = read_jsonl(expected_cases_path)
        expected_ids = [str(item.get("case_id")) for item in expected]
        missing = sorted(set(expected_ids) - set(case_ids))
        extra = sorted(set(case_ids) - set(expected_ids))
        if missing:
            errors.append(f"missing case_ids: {missing}")
        if extra:
            errors.append(f"extra case_ids: {extra}")
        if len(case_ids) != len(expected_ids):
            errors.append(
                f"prediction_count ({len(case_ids)}) != expected_case_count ({len(expected_ids)})"
            )

    return {
        "valid": not errors,
        "prediction_count": len(records),
        "expected_case_count": len(expected_ids) if expected_cases_path else None,
        "errors": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA)
    parser.add_argument(
        "--expected-cases",
        type=Path,
        help="Runner input_cases.jsonl used to enforce complete case coverage.",
    )
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    result = validate_predictions(
        predictions_path=args.predictions,
        schema_path=args.schema,
        expected_cases_path=args.expected_cases,
    )
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif result["valid"]:
        print(
            f"Predictions valid: count={result['prediction_count']} path={args.predictions}"
        )
    else:
        print(f"Predictions invalid: path={args.predictions}")
        for error in result["errors"]:
            print(f"- {error}")
        return 1
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
