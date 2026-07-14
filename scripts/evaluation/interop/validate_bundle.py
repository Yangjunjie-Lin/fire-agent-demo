from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
SCHEMA_DIR = REPO_ROOT / "schemas" / "firebench_interop_v1"
GOLD_KEY_PREFIXES = ("expected_", "gold_")
GOLD_KEYS = {
    "gold",
    "annotation",
    "annotation_hints",
    "annotation_notes",
    "label",
    "labels",
    "gold_labels",
    "reference_answer",
    "target_output",
}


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


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_with_jsonschema(payload: dict[str, Any], schema_path: Path) -> None:
    try:
        from jsonschema import Draft202012Validator
    except ImportError:
        return
    schema = read_json(schema_path)
    Draft202012Validator(schema).validate(payload)


def find_gold_keys(value: Any, path: str = "$") -> list[str]:
    if isinstance(value, list):
        found: list[str] = []
        for index, item in enumerate(value):
            found.extend(find_gold_keys(item, f"{path}[{index}]"))
        return found
    if not isinstance(value, dict):
        return []
    found = []
    for key, item in value.items():
        normalized = key.lower()
        if normalized in GOLD_KEYS or normalized.startswith(GOLD_KEY_PREFIXES):
            found.append(f"{path}.{key}")
        found.extend(find_gold_keys(item, f"{path}.{key}"))
    return found


def validate_manifest(bundle_dir: Path) -> dict[str, Any]:
    manifest_path = bundle_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"missing manifest: {manifest_path}")
    manifest = read_json(manifest_path)
    bundle_type = manifest.get("bundle_type")
    if bundle_type == "runner":
        validate_with_jsonschema(manifest, SCHEMA_DIR / "runner_bundle_manifest.schema.json")
    elif bundle_type == "evaluator":
        validate_with_jsonschema(manifest, SCHEMA_DIR / "evaluator_bundle_manifest.schema.json")
    else:
        raise ValueError("manifest.bundle_type must be 'runner' or 'evaluator'")
    return manifest


def validate_checksums(bundle_dir: Path, manifest: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    checksums = manifest.get("checksums", {})
    for relative in manifest.get("files", {}).values():
        path = bundle_dir / relative
        if not path.is_file():
            errors.append(f"missing file: {relative}")
            continue
        expected = checksums.get(relative)
        actual = sha256_file(path)
        if expected != actual:
            errors.append(f"checksum mismatch: {relative}")
    return errors


def validate_runner_no_gold(bundle_dir: Path, manifest: dict[str, Any]) -> list[str]:
    if manifest.get("bundle_type") != "runner":
        return []
    input_cases = manifest.get("files", {}).get("input_cases")
    if not input_cases:
        return ["runner manifest missing files.input_cases"]
    findings: list[str] = []
    for case in read_jsonl(bundle_dir / input_cases):
        findings.extend(find_gold_keys(case, f"case[{case.get('case_id', 'unknown')}]"))
    return [f"runner input contains gold-like field: {item}" for item in findings]


def validate_bundle(bundle_dir: Path) -> dict[str, Any]:
    manifest = validate_manifest(bundle_dir)
    errors = validate_checksums(bundle_dir, manifest)
    errors.extend(validate_runner_no_gold(bundle_dir, manifest))
    return {
        "bundle": str(bundle_dir),
        "bundle_type": manifest.get("bundle_type"),
        "case_count": manifest.get("case_count"),
        "valid": not errors,
        "errors": errors,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate FireBench interop bundle structure and checksums.")
    parser.add_argument("bundle_dir", type=Path)
    parser.add_argument("--json", action="store_true", help="Print machine-readable validation result.")
    args = parser.parse_args()

    result = validate_bundle(args.bundle_dir)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif result["valid"]:
        print(f"Bundle valid: type={result['bundle_type']} cases={result['case_count']} path={args.bundle_dir}")
    else:
        print(f"Bundle invalid: path={args.bundle_dir}")
        for error in result["errors"]:
            print(f"- {error}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
