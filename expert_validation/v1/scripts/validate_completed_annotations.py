"""Validate a completed annotator JSONL file against the frozen packet/schema."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def validate_completed(
    annotation_path: Path,
    packet_path: Path,
    schema_path: Path,
    *,
    allow_empty: bool = False,
) -> dict[str, Any]:
    annotations = load_jsonl(annotation_path)
    packet = load_jsonl(packet_path)
    if not annotations and allow_empty:
        return {"status": "PENDING", "record_count": 0, "errors": []}
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    errors: list[str] = []
    aliases = [row.get("annotator_case_id") for row in annotations]
    if len(annotations) != len(packet):
        errors.append(f"expected {len(packet)} records, found {len(annotations)}")
    if len(set(aliases)) != len(aliases):
        errors.append("duplicate annotator_case_id")
    expected = {row["annotator_case_id"] for row in packet}
    if set(aliases) != expected:
        errors.append("completed aliases do not exactly match the packet")
    for index, row in enumerate(annotations, 1):
        for error in sorted(validator.iter_errors(row), key=lambda item: list(item.path)):
            errors.append(f"line {index}: {error.message}")
    return {
        "status": "PASS" if not errors else "FAIL",
        "record_count": len(annotations),
        "errors": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("annotation_path", type=Path)
    parser.add_argument("--packet", type=Path, required=True)
    parser.add_argument("--schema", type=Path)
    parser.add_argument("--allow-empty", action="store_true")
    args = parser.parse_args()
    schema = args.schema or Path(__file__).resolve().parents[1] / "annotation_schema.json"
    result = validate_completed(
        args.annotation_path, args.packet, schema, allow_empty=args.allow_empty
    )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] in {"PASS", "PENDING"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
