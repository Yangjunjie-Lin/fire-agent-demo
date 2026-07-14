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

FORMAL_ELIGIBLE_SET_BY_ALLOWED = frozenset(
    {
        "validator",
        "freeze_validator",
        "validators",
        "formal_gate_effective_contract_and_post_run_integrity",
    }
)


def _skipped(reason: str) -> dict[str, Any]:
    return {
        "experiment_manifest_validation_passed": None,
        "status": "skipped",
        "reason": reason,
        "errors": [],
        "checked_path": None,
    }


def _validate_formal_eligibility_evidence(evidence: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(evidence, dict):
        return ["formal_eligibility_evidence must be an object when formal_eligible=true"]
    checks = (
        ("formal_mode", True),
        ("parent_formal_gate_passed", True),
        ("pre_execution_effective_contract_passed", True),
        ("post_execution_integrity_passed", True),
        ("effective_experiment_contract_passed", True),
        ("effective_manifest_validation_passed", True),
        ("performance_integrity_passed", True),
        ("resource_mutation_detected", False),
        ("git_clean_at_start", True),
    )
    for key, expected in checks:
        if evidence.get(key) is not expected:
            errors.append(
                f"formal_eligibility_evidence.{key} must be {expected!r}, "
                f"got {evidence.get(key)!r}"
            )
    failure_count = evidence.get("formal_case_failure_count")
    try:
        if int(failure_count or 0) != 0:
            errors.append("formal_eligibility_evidence.formal_case_failure_count must be 0")
    except (TypeError, ValueError):
        errors.append("formal_eligibility_evidence.formal_case_failure_count must be 0")
    behind = evidence.get("behind_main")
    if behind != 0:
        errors.append(f"formal_eligibility_evidence.behind_main must be 0, got {behind!r}")
    return errors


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

    if manifest.get("formal_eligible") is True:
        set_by = manifest.get("formal_eligible_set_by")
        if set_by not in FORMAL_ELIGIBLE_SET_BY_ALLOWED:
            errors.append(
                f"formal_eligible=true requires allowed formal_eligible_set_by, got {set_by!r}"
            )
        if manifest.get("formal_mode") is not True:
            errors.append("formal_eligible=true requires manifest.formal_mode=true")
        experiment_formal_eligible = manifest.get("experiment_formal_eligible")
        if experiment_formal_eligible is not None and experiment_formal_eligible is not True:
            errors.append("formal_eligible=true requires experiment_formal_eligible=true")
        if (
            experiment_formal_eligible is not None
            and bool(experiment_formal_eligible) != bool(manifest.get("formal_eligible"))
        ):
            errors.append(
                "formal_eligible and experiment_formal_eligible must match when both present"
            )
        evidence = manifest.get("formal_eligibility_evidence")
        if not evidence:
            errors.append(
                "formal_eligible=true requires complete formal_eligibility_evidence"
            )
        else:
            errors.extend(_validate_formal_eligibility_evidence(evidence))
            if evidence.get("formal_mode") is not True:
                errors.append("formal_eligibility_evidence.formal_mode must be true")
            if (
                manifest.get("formal_mode") is not None
                and evidence.get("formal_mode") != manifest.get("formal_mode")
            ):
                errors.append(
                    "manifest.formal_mode must match formal_eligibility_evidence.formal_mode"
                )
        if manifest.get("effective_experiment_contract_passed") is not True:
            errors.append("formal_eligible=true requires effective_experiment_contract_passed=true")
        if manifest.get("pre_execution_effective_contract_passed") is not True:
            errors.append(
                "formal_eligible=true requires pre_execution_effective_contract_passed=true"
            )
        if manifest.get("post_execution_integrity_passed") is not True:
            errors.append(
                "formal_eligible=true requires post_execution_integrity_passed=true"
            )
        if manifest.get("performance_integrity_passed") is not True:
            errors.append("formal_eligible=true requires performance_integrity_passed=true")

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
