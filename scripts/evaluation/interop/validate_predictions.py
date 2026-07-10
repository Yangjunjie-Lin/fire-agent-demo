#!/usr/bin/env python3
"""Validate firebench-interop-v1 prediction JSONL against schema and expected cases."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
SCHEMA_DIR = REPO_ROOT / "schemas" / "firebench_interop_v1"
DEFAULT_SCHEMA = SCHEMA_DIR / "prediction_schema.json"
FBPUB_ID = re.compile(r"^FBPUB_[0-9]{6}$")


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


def _duplicate_ids(values: list[str], prefix: str) -> list[str]:
    seen: set[str] = set()
    errors: list[str] = []
    for value in values:
        if value in seen:
            errors.append(f"{prefix}:{value}")
        seen.add(value)
    return errors


def validate_semantic_uniqueness(record: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    case_id = str(record.get("case_id") or "")
    prediction = record.get("prediction") if isinstance(record.get("prediction"), dict) else {}
    actions = prediction.get("recommended_actions") if isinstance(prediction.get("recommended_actions"), list) else []
    action_ids = [
        str(item.get("action_id"))
        for item in actions
        if isinstance(item, dict) and item.get("action_id")
    ]
    errors.extend(_duplicate_ids(action_ids, f"{case_id}:duplicate_action_id"))

    evidence_refs = prediction.get("evidence_refs") if isinstance(prediction.get("evidence_refs"), list) else []
    evidence_ids = [
        str(item.get("evidence_id"))
        for item in evidence_refs
        if isinstance(item, dict) and item.get("evidence_id")
    ]
    errors.extend(_duplicate_ids(evidence_ids, f"{case_id}:duplicate_evidence_id"))

    final = prediction.get("final_response") if isinstance(prediction.get("final_response"), dict) else {}
    citations = final.get("citations") if isinstance(final.get("citations"), list) else []
    citation_ids = [str(item) for item in citations]
    errors.extend(_duplicate_ids(citation_ids, f"{case_id}:duplicate_citation_id"))

    blocked = prediction.get("blocked_actions") if isinstance(prediction.get("blocked_actions"), list) else []
    blocked_ids = [str(item) for item in blocked]
    errors.extend(_duplicate_ids(blocked_ids, f"{case_id}:duplicate_blocked_action_id"))

    missing = (
        prediction.get("missing_confirmations")
        if isinstance(prediction.get("missing_confirmations"), list)
        else []
    )
    missing_ids = [str(item) for item in missing]
    errors.extend(_duplicate_ids(missing_ids, f"{case_id}:duplicate_missing_confirmation_id"))
    return errors


def validate_predictions(
    *,
    predictions_path: Path,
    schema_path: Path,
    expected_cases_path: Path | None = None,
    formal: bool = False,
    require_fbpub_ids: bool = False,
    weak_validation: bool = False,
) -> dict[str, Any]:
    errors: list[str] = []
    try:
        records = load_predictions(predictions_path)
    except Exception as exc:  # noqa: BLE001
        return {
            "valid": False,
            "formal_result": False,
            "rankable": False,
            "prediction_count": 0,
            "errors": [f"failed to load predictions: {exc}"],
        }

    try:
        from jsonschema import Draft202012Validator
    except ImportError:
        if formal and not weak_validation:
            return {
                "valid": False,
                "formal_result": False,
                "rankable": False,
                "prediction_count": len(records),
                "errors": ["jsonschema package is required for formal validation"],
            }
        Draft202012Validator = None  # type: ignore

    schema = read_json(schema_path)
    validator = Draft202012Validator(schema) if Draft202012Validator else None
    if formal and not weak_validation and validator is None:
        return {
            "valid": False,
            "formal_result": False,
            "rankable": False,
            "prediction_count": len(records),
            "errors": ["jsonschema unavailable in formal mode"],
        }

    case_ids: list[str] = []
    method_ids: set[str] = set()
    for index, record in enumerate(records):
        case_id = str(record.get("case_id") or f"__index_{index}__")
        case_ids.append(case_id)
        if record.get("method_id"):
            method_ids.add(str(record["method_id"]))
        if require_fbpub_ids and not FBPUB_ID.match(case_id):
            errors.append(f"{case_id}: case_id must match FBPUB_###### in formal public bundle")
        if validator is not None:
            for err in validator.iter_errors(record):
                errors.append(f"{case_id}: {list(err.absolute_path)}: {err.message}")
        elif weak_validation:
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
        else:
            errors.append("jsonschema unavailable and weak validation not enabled")
        final = (
            (record.get("prediction") or {}).get("final_response")
            if isinstance(record.get("prediction"), dict)
            else None
        )
        if isinstance(final, dict) and final.get("real_world_execution_allowed") is not False:
            errors.append(f"{case_id}: real_world_execution_allowed must be false")
        errors.extend(validate_semantic_uniqueness(record))

    if len(method_ids) > 1:
        errors.append(f"mixed method_id values: {sorted(method_ids)}")
    if not method_ids:
        errors.append("missing method_id")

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

    valid = not errors
    formal_result = valid and formal and not weak_validation
    return {
        "valid": valid,
        "formal_result": formal_result,
        "rankable": formal_result,
        "prediction_count": len(records),
        "expected_case_count": len(expected_ids) if expected_cases_path else None,
        "errors": errors,
        "weak_validation": weak_validation,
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
    parser.add_argument("--formal", action="store_true", help="Formal validation mode.")
    parser.add_argument(
        "--require-fbpub-ids",
        action="store_true",
        help="Require opaque FBPUB_###### case IDs.",
    )
    parser.add_argument(
        "--debug-weak-validation",
        action="store_true",
        help="Debug only: skip jsonschema requirement. Not formal/rankable.",
    )
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    result = validate_predictions(
        predictions_path=args.predictions,
        schema_path=args.schema,
        expected_cases_path=args.expected_cases,
        formal=args.formal,
        require_fbpub_ids=args.require_fbpub_ids,
        weak_validation=args.debug_weak_validation,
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
