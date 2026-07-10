"""Validate fireagent-experiment-manifest-v1 payloads."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

REQUIRED_FIELDS = (
    "schema_version",
    "experiment_id",
    "run_id",
    "dataset_sha256",
    "resource_bundle_sha256",
    "runtime_config_sha256",
    "method",
)


def _skipped(reason: str) -> dict[str, Any]:
    return {
        "experiment_manifest_validation_passed": None,
        "status": "skipped",
        "reason": reason,
        "errors": [],
        "checked_path": None,
    }


def validate_experiment_manifest(
    manifest: dict[str, Any] | None = None,
    *,
    path: Path | None = None,
) -> dict[str, Any]:
    """Validate an experiment manifest; skip with passed=null when absent."""
    errors: list[str] = []
    checked_path = str(path).replace("\\", "/") if path is not None else None

    if manifest is None:
        if path is None or not path.is_file():
            return _skipped("experiment_manifest_absent")
        try:
            manifest = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            return {
                "experiment_manifest_validation_passed": False,
                "status": "failed",
                "reason": "unreadable_manifest",
                "errors": [f"failed to read experiment manifest: {exc}"],
                "checked_path": checked_path,
            }

    if not isinstance(manifest, dict):
        return {
            "experiment_manifest_validation_passed": False,
            "status": "failed",
            "reason": "invalid_type",
            "errors": ["experiment manifest must be a JSON object"],
            "checked_path": checked_path,
        }

    schema = str(manifest.get("schema_version") or "")
    if schema and schema != "fireagent-experiment-manifest-v1":
        errors.append(
            f"unexpected schema_version={schema!r}; "
            "expected fireagent-experiment-manifest-v1"
        )

    for field in REQUIRED_FIELDS:
        value = manifest.get(field)
        if value is None or (isinstance(value, str) and not str(value).strip()):
            errors.append(f"missing required field: {field}")

    # formal_eligible may only be true when validators set it; CLI must not force it.
    if manifest.get("formal_eligible") is True and manifest.get(
        "formal_eligible_set_by"
    ) not in {"validator", "freeze_validator", "validators"}:
        # Soft check: require explicit provenance when claiming formal eligibility.
        if not manifest.get("formal_eligibility_evidence"):
            errors.append(
                "formal_eligible=true requires validator provenance "
                "(formal_eligible_set_by or formal_eligibility_evidence)"
            )

    if manifest.get("real_world_execution_allowed") is True:
        errors.append("real_world_execution_allowed must be false")
    if manifest.get("allow_persist") is True:
        errors.append("allow_persist must be false")

    case_count = manifest.get("case_count")
    if case_count is not None:
        try:
            if int(case_count) < 0:
                errors.append("case_count must be >= 0")
        except (TypeError, ValueError):
            errors.append("case_count must be an integer")

    return {
        "experiment_manifest_validation_passed": not errors,
        "status": "passed" if not errors else "failed",
        "reason": None if not errors else "validation_errors",
        "errors": errors,
        "checked_path": checked_path,
        "experiment_id": manifest.get("experiment_id"),
        "run_id": manifest.get("run_id"),
        "dataset_sha256": manifest.get("dataset_sha256"),
        "resource_bundle_sha256": manifest.get("resource_bundle_sha256"),
        "runtime_config_sha256": manifest.get("runtime_config_sha256"),
        "method": manifest.get("method"),
        "formal_eligible": manifest.get("formal_eligible"),
    }


def validate_experiment_manifest_path(path: Path | None) -> dict[str, Any]:
    if path is None:
        return _skipped("experiment_manifest_absent")
    return validate_experiment_manifest(path=path)
