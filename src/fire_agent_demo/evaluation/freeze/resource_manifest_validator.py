"""Validate fireagent-resource-manifest-v1 experiment artifacts."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

REQUIRED_FIELDS = (
    "schema_version",
    "bundle_id",
    "resource_bundle_sha256",
    "bundle_config_sha256",
)

SHA_RE = re.compile(r"^[0-9a-f]{16,64}$", re.IGNORECASE)
REVIEW_COUNT_KEYS = (
    "approved",
    "adjudicated",
    "verified",
    "reviewed",
    "candidate",
    "missing",
    "other",
)


def _skipped(reason: str) -> dict[str, Any]:
    return {
        "resource_manifest_validation_passed": None,
        "status": "skipped",
        "reason": reason,
        "errors": [],
        "checked_path": None,
    }


def _sha_ok(value: Any) -> bool:
    return isinstance(value, str) and bool(SHA_RE.match(value.strip()))


def validate_resource_manifest(
    manifest: dict[str, Any] | None = None,
    *,
    path: Path | None = None,
) -> dict[str, Any]:
    """Validate a resource manifest payload or file."""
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

    if not _sha_ok(manifest.get("resource_bundle_sha256")):
        errors.append("resource_bundle_sha256 missing or invalid")
    if not _sha_ok(manifest.get("bundle_config_sha256")):
        errors.append("bundle_config_sha256 missing or invalid")

    if manifest.get("real_world_execution_allowed") is True:
        errors.append("real_world_execution_allowed must be false for formal artifacts")

    is_ablation = bool(
        manifest.get("resource_ablation_id")
        or manifest.get("parent_resource_bundle_sha256")
        or manifest.get("parent_resource_bundle_id")
    )
    if is_ablation:
        for field in (
            "parent_resource_bundle_id",
            "parent_resource_bundle_sha256",
            "effective_resource_bundle_id",
            "effective_resource_bundle_sha256",
        ):
            value = manifest.get(field)
            if value is None or (isinstance(value, str) and not value.strip()):
                errors.append(f"ablation manifest missing {field}")
        if not _sha_ok(manifest.get("parent_resource_bundle_sha256")):
            errors.append("parent_resource_bundle_sha256 missing or invalid")
        if not _sha_ok(manifest.get("effective_resource_bundle_sha256")):
            errors.append("effective_resource_bundle_sha256 missing or invalid")
    else:
        if manifest.get("parent_resource_bundle_sha256") not in (None, ""):
            errors.append("non-ablation manifest must not set parent_resource_bundle_sha256")

    disabled = manifest.get("disabled_resources")
    if disabled is not None:
        if not isinstance(disabled, list):
            errors.append("disabled_resources must be a list")
        else:
            normalized = [str(item).strip().lower() for item in disabled if str(item).strip()]
            if len(normalized) != len(set(normalized)):
                errors.append("disabled_resources contains duplicates")

    rule_layer = manifest.get("rule_layer") or {}
    knowledge_layer = manifest.get("knowledge_layer") or {}
    if isinstance(rule_layer, dict) and manifest.get("effective_rule_count") is not None:
        if int(rule_layer.get("record_count") or 0) != int(manifest["effective_rule_count"]):
            errors.append("effective_rule_count does not match rule_layer.record_count")
    if isinstance(knowledge_layer, dict):
        if manifest.get("effective_evidence_chunk_count") is not None:
            if int(knowledge_layer.get("evidence_chunk_count") or 0) != int(
                manifest["effective_evidence_chunk_count"]
            ):
                errors.append(
                    "effective_evidence_chunk_count does not match knowledge_layer.evidence_chunk_count"
                )
        if manifest.get("effective_triple_count") is not None:
            if int(knowledge_layer.get("triple_count") or 0) != int(
                manifest["effective_triple_count"]
            ):
                errors.append(
                    "effective_triple_count does not match knowledge_layer.triple_count"
                )

    review_counts = manifest.get("review_counts")
    if manifest.get("formal_resource_eligible") is True:
        if manifest.get("actual_review_status") != "approved_only":
            errors.append(
                "formal_resource_eligible=true requires actual_review_status=approved_only"
            )
        if isinstance(review_counts, dict):
            for key in ("candidate", "missing", "other"):
                if int(review_counts.get(key) or 0) > 0:
                    errors.append(
                        f"formal_resource_eligible=true but review_counts.{key} > 0"
                    )

    return {
        "resource_manifest_validation_passed": not errors,
        "status": "passed" if not errors else "failed",
        "reason": None if not errors else "validation_errors",
        "errors": errors,
        "checked_path": checked_path,
        "bundle_id": manifest.get("bundle_id"),
        "resource_bundle_sha256": manifest.get("resource_bundle_sha256"),
        "bundle_config_sha256": manifest.get("bundle_config_sha256"),
        "is_ablation": is_ablation,
    }


def validate_resource_manifest_path(path: Path | None) -> dict[str, Any]:
    if path is None:
        return _skipped("resource_manifest_absent")
    return validate_resource_manifest(path=path)
