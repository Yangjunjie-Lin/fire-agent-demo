"""Versioned, remote-independent ESCP integration lineage validation."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any


SCHEMA_VERSION = "escp-integration-lineage-v1"
FULL_SHA = re.compile(r"^[0-9a-f]{40}$")
SHORT_SHA = re.compile(r"^[0-9a-f]{7,40}$")
REQUIRED_FIELDS = (
    "schema_version",
    "integration_name",
    "integration_base_sha",
    "completion_source_sha",
    "completion_source_branch",
    "integration_strategy",
    "patch_equivalent_develop_commits",
    "completion_only_delta_commit",
    "historical_record",
)


def load_integration_lineage(path: Path) -> dict[str, Any]:
    """Load lineage from the checked-out file without consulting Git remotes."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("integration lineage must be a JSON object")
    return payload


def validate_integration_lineage(payload: dict[str, Any]) -> list[str]:
    """Return stable machine-readable validation errors."""
    errors: list[str] = []
    for field in REQUIRED_FIELDS:
        if field not in payload:
            errors.append(f"missing_required_field:{field}")
    if payload.get("schema_version") != SCHEMA_VERSION:
        errors.append("invalid_schema_version")
    if not str(payload.get("integration_name") or "").strip():
        errors.append("integration_name_empty")
    if not FULL_SHA.fullmatch(str(payload.get("integration_base_sha") or "")):
        errors.append("integration_base_sha_invalid")
    if not FULL_SHA.fullmatch(str(payload.get("completion_source_sha") or "")):
        errors.append("completion_source_sha_invalid")
    if not FULL_SHA.fullmatch(str(payload.get("completion_only_delta_commit") or "")):
        errors.append("completion_only_delta_commit_invalid")
    if payload.get("completion_only_delta_commit") != payload.get("completion_source_sha"):
        errors.append("completion_delta_source_mismatch")
    if not str(payload.get("completion_source_branch") or "").strip():
        errors.append("completion_source_branch_empty")
    if payload.get("integration_strategy") != "semantic_replay_on_latest_develop":
        errors.append("invalid_integration_strategy")
    pairs = payload.get("patch_equivalent_develop_commits")
    if not isinstance(pairs, list) or not pairs:
        errors.append("patch_equivalent_develop_commits_invalid")
    else:
        for index, pair in enumerate(pairs):
            if not isinstance(pair, dict):
                errors.append(f"patch_equivalent_pair_invalid:{index}")
                continue
            for field in ("completion_commit", "develop_commit"):
                if not SHORT_SHA.fullmatch(str(pair.get(field) or "")):
                    errors.append(f"patch_equivalent_sha_invalid:{index}:{field}")
    if payload.get("historical_record") is not True:
        errors.append("historical_record_not_true")
    return errors


def integration_lineage_sha256(path: Path) -> str:
    payload = load_integration_lineage(path)
    canonical = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


__all__ = [
    "SCHEMA_VERSION",
    "integration_lineage_sha256",
    "load_integration_lineage",
    "validate_integration_lineage",
]
