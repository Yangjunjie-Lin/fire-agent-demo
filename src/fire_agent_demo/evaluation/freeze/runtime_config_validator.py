"""Validate runtime config artifacts bound into freeze / experiment runs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

REQUIRED_RESOLVED_KEYS = (
    "schema_version",
    "config_id",
)

REQUIRED_MANIFEST_KEYS = (
    "runtime_config_id",
    "runtime_config_sha256",
)


def _skipped(reason: str) -> dict[str, Any]:
    return {
        "runtime_config_validation_passed": None,
        "status": "skipped",
        "reason": reason,
        "errors": [],
        "checked_paths": [],
    }


def _load_mapping(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() in {".yaml", ".yml"}:
        payload = yaml.safe_load(text)
    else:
        payload = json.loads(text)
    if not isinstance(payload, dict):
        raise ValueError(f"{path}: expected mapping")
    return payload


def validate_runtime_config_artifacts(
    *,
    resolved_config_path: Path | None = None,
    experiment_manifest: dict[str, Any] | None = None,
    experiment_manifest_path: Path | None = None,
) -> dict[str, Any]:
    """Validate runtime config resolved file and/or experiment manifest bindings.

    Skips with passed=null when no runtime evidence is present.
    """
    errors: list[str] = []
    checked: list[str] = []

    manifest = experiment_manifest
    if manifest is None and experiment_manifest_path is not None:
        if experiment_manifest_path.is_file():
            try:
                manifest = json.loads(
                    experiment_manifest_path.read_text(encoding="utf-8")
                )
                checked.append(str(experiment_manifest_path).replace("\\", "/"))
            except (OSError, json.JSONDecodeError) as exc:
                return {
                    "runtime_config_validation_passed": False,
                    "status": "failed",
                    "reason": "unreadable_experiment_manifest",
                    "errors": [f"failed to read experiment manifest: {exc}"],
                    "checked_paths": [
                        str(experiment_manifest_path).replace("\\", "/")
                    ],
                }

    resolved: dict[str, Any] | None = None
    if resolved_config_path is not None and resolved_config_path.is_file():
        checked.append(str(resolved_config_path).replace("\\", "/"))
        try:
            resolved = _load_mapping(resolved_config_path)
        except (OSError, ValueError, yaml.YAMLError, json.JSONDecodeError) as exc:
            errors.append(f"failed to read runtime config: {exc}")

    has_manifest_binding = isinstance(manifest, dict) and any(
        manifest.get(key) for key in REQUIRED_MANIFEST_KEYS
    )
    if resolved is None and not has_manifest_binding:
        return _skipped("runtime_config_evidence_absent")

    if resolved is not None:
        schema = str(resolved.get("schema_version") or "")
        if schema and schema != "fireagent-runtime-config-v1":
            errors.append(
                f"unexpected runtime schema_version={schema!r}; "
                "expected fireagent-runtime-config-v1"
            )
        for key in REQUIRED_RESOLVED_KEYS:
            value = resolved.get(key)
            if value is None or (isinstance(value, str) and not value.strip()):
                errors.append(f"resolved runtime config missing: {key}")
        safety = resolved.get("safety") if isinstance(resolved.get("safety"), dict) else {}
        execution = (
            resolved.get("execution")
            if isinstance(resolved.get("execution"), dict)
            else {}
        )
        if safety.get("real_world_execution_allowed") is True or execution.get(
            "real_world_execution_allowed"
        ) is True:
            errors.append("runtime real_world_execution_allowed must be false")
        if execution.get("allow_persist") is True:
            errors.append("runtime allow_persist must be false for formal runs")

    if isinstance(manifest, dict) and has_manifest_binding:
        for key in REQUIRED_MANIFEST_KEYS:
            value = manifest.get(key)
            if value is None or (isinstance(value, str) and not str(value).strip()):
                errors.append(f"experiment manifest missing: {key}")
        if resolved is not None:
            config_id = resolved.get("config_id")
            manifest_id = manifest.get("runtime_config_id")
            if config_id and manifest_id and config_id != manifest_id:
                errors.append(
                    f"runtime_config_id mismatch: resolved={config_id} "
                    f"manifest={manifest_id}"
                )

    return {
        "runtime_config_validation_passed": not errors,
        "status": "passed" if not errors else "failed",
        "reason": None if not errors else "validation_errors",
        "errors": errors,
        "checked_paths": checked,
        "runtime_config_id": (
            (resolved or {}).get("config_id")
            if resolved
            else (manifest or {}).get("runtime_config_id")
        ),
        "runtime_config_sha256": (manifest or {}).get("runtime_config_sha256"),
    }
