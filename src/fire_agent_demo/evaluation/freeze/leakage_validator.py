"""Scan interop runner bundles for gold / label leakage."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


FORBIDDEN_KEYS = frozenset(
    {
        "category",
        "severity",
        "gold",
        "source_type",
        "source_ref",
        "track_tags",
        "annotation",
    }
)

# Additional nested / alias keys that must not appear in runner input cases.
EXTENDED_FORBIDDEN_KEYS = frozenset(
    {
        "canonical_case_id",
        "gold_labels",
        "annotation_hints",
        "annotation_notes",
        "curated_seed_category",
        "label",
        "labels",
    }
)


def _find_forbidden_keys(
    value: Any,
    *,
    path: str,
    forbidden: frozenset[str],
) -> list[str]:
    findings: list[str] = []
    if isinstance(value, list):
        for index, item in enumerate(value):
            findings.extend(
                _find_forbidden_keys(item, path=f"{path}[{index}]", forbidden=forbidden)
            )
        return findings
    if not isinstance(value, dict):
        return findings
    for key, item in value.items():
        key_path = f"{path}.{key}"
        if str(key).lower() in forbidden:
            findings.append(key_path)
        findings.extend(_find_forbidden_keys(item, path=key_path, forbidden=forbidden))
    return findings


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


def scan_runner_input_cases(
    input_cases_path: Path,
    *,
    forbidden_keys: frozenset[str] | None = None,
) -> dict[str, Any]:
    """Scan a single ``input_cases.jsonl`` for forbidden leakage keys."""
    forbidden = forbidden_keys or (FORBIDDEN_KEYS | EXTENDED_FORBIDDEN_KEYS)
    errors: list[str] = []
    scanned_files: list[str] = []

    if not input_cases_path.is_file():
        return {
            "interop_runner_leakage_scan_passed": False,
            "errors": [f"missing input_cases: {input_cases_path}"],
            "scanned_files": [],
        }

    scanned_files.append(str(input_cases_path).replace("\\", "/"))
    try:
        cases = read_jsonl(input_cases_path)
    except Exception as exc:  # noqa: BLE001 - surface parse failures as scan errors
        return {
            "interop_runner_leakage_scan_passed": False,
            "errors": [f"failed to parse {input_cases_path}: {exc}"],
            "scanned_files": scanned_files,
        }

    for case in cases:
        case_id = case.get("case_id", "unknown")
        findings = _find_forbidden_keys(
            case, path=f"case[{case_id}]", forbidden=forbidden
        )
        for finding in findings:
            errors.append(f"forbidden key in runner input: {finding}")

    return {
        "interop_runner_leakage_scan_passed": not errors,
        "errors": errors,
        "scanned_files": scanned_files,
    }


def validate_runner_leakage(
    runner_roots: list[Path] | Path,
    *,
    forbidden_keys: frozenset[str] | None = None,
) -> dict[str, Any]:
    """Scan one or more runner bundle roots for ``input_cases.jsonl`` leakage."""
    roots = [runner_roots] if isinstance(runner_roots, Path) else list(runner_roots)
    errors: list[str] = []
    scanned_files: list[str] = []

    if not roots:
        return {
            "interop_runner_leakage_scan_passed": False,
            "errors": ["no runner roots provided"],
            "scanned_files": [],
        }

    for root in roots:
        candidates: list[Path] = []
        direct = root / "input_cases.jsonl"
        if direct.is_file():
            candidates.append(direct)
        elif root.is_file() and root.name == "input_cases.jsonl":
            candidates.append(root)
        elif root.is_dir():
            candidates.extend(sorted(root.rglob("input_cases.jsonl")))

        if not candidates:
            errors.append(f"no input_cases.jsonl under {root}")
            continue

        for path in candidates:
            report = scan_runner_input_cases(path, forbidden_keys=forbidden_keys)
            errors.extend(report["errors"])
            scanned_files.extend(report["scanned_files"])

    return {
        "interop_runner_leakage_scan_passed": not errors,
        "errors": errors,
        "scanned_files": scanned_files,
    }
