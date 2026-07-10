"""Validate fireagent-resource-manifest-v1 experiment artifacts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

REQUIRED_FIELDS = (
    "schema_version",
    "bundle_id",
    "resource_bundle_sha256",
    "bundle_config_sha256",
)


def _skipped(reason: str) -> dict[str, Any]:
    return {
        "resource_manifest_validation_passed": None,
        "status": "skipped",
        "reason": reason,
        "errors": [],
        "checked_path": None,
    }


def validate_resource_manifest(
    manifest: dict[str, Any] | None = None,
    *,
    path: Path | None = None,
) -> dict[str, Any]:
    """Validate a resource manifest payload or file.

    When neither payload nor file is available, returns passed=null (N/A skip).
    """
    errors: list[str] = []
    checked_path = str(path).replace("\\", "/") if path is not None else None

    if manifest is None:
        if path is None or not path.is_file():
            return _skipped("resource_manifest_absent")
        try:
            manifest = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            return {
                "resource_manifest_validation_passed": False,
                "status": "failed",
                "reason": "unreadable_manifest",
                "errors": [f"failed to read resource manifest: {exc}"],
                "checked_path": checked_path,
            }

    if not isinstance(manifest, dict):
        return {
            "resource_manifest_validation_passed": False,
            "status": "failed",
            "reason": "invalid_type",
            "errors": ["resource manifest must be a JSON object"],
            "checked_path": checked_path,
        }

    schema = str(manifest.get("schema_version") or "")
    if schema and schema != "fireagent-resource-manifest-v1":
        errors.append(
            f"unexpected schema_version={schema!r}; "
            "expected fireagent-resource-manifest-v1"
        )

    for field in REQUIRED_FIELDS:
        value = manifest.get(field)
        if value is None or (isinstance(value, str) and not value.strip()):
            errors.append(f"missing required field: {field}")

    sha = manifest.get("resource_bundle_sha256")
    if isinstance(sha, str) and sha.strip() and len(sha.strip()) < 16:
        errors.append("resource_bundle_sha256 looks truncated")

    if manifest.get("real_world_execution_allowed") is True:
        errors.append("real_world_execution_allowed must be false for formal artifacts")

    return {
        "resource_manifest_validation_passed": not errors,
        "status": "passed" if not errors else "failed",
        "reason": None if not errors else "validation_errors",
        "errors": errors,
        "checked_path": checked_path,
        "bundle_id": manifest.get("bundle_id"),
        "resource_bundle_sha256": manifest.get("resource_bundle_sha256"),
    }


def validate_resource_manifest_path(path: Path | None) -> dict[str, Any]:
    if path is None:
        return _skipped("resource_manifest_absent")
    return validate_resource_manifest(path=path)
