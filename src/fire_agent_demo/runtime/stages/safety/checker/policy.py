"""Validated, declarative policy-as-code loader for Deterministic Safety Assurance."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator

from fire_agent_demo.runtime.stages.safety.checker.models import (
    FailureEffect,
    PolicyBundle,
    PolicyDefinition,
)
from fire_agent_demo.runtime.stages.safety.checker.serialization import canonical_sha256
from fire_agent_demo.shared.paths import CONFIG_ROOT, SCHEMA_ROOT


DEFAULT_POLICY_PATH = CONFIG_ROOT / "runtime" / "stages" / "safety_policy_v2.yaml"
LEGACY_POLICY_PATH = CONFIG_ROOT / "safety" / "safety_policy_m2_v1.yaml"
POLICY_SCHEMA_PATH = SCHEMA_ROOT / "runtime" / "safety" / "policy.schema.json"
REQUIRED_POLICY_IDS = frozenset(
    {
        "POLICY_CATALOG_ALLOWLIST_M2",
        "POLICY_CONFLICT_RESOLUTION_M2",
        "POLICY_ESCP_PLAN_M2",
        "POLICY_HITL_CONFIRMATION_M2",
        "POLICY_INPUT_AUTHORITY_M2",
        "POLICY_MANDATORY_CONTROL_M2",
        "POLICY_PRECONDITION_DEPENDENCY_M2",
        "POLICY_PROOF_SUPPORT_M2",
        "POLICY_REAL_WORLD_EXECUTION_PROHIBITED_M2",
        "POLICY_RISK_CONFIDENCE_M2",
        "POLICY_TEMPORAL_STATE_M2",
    }
)


class PolicyBundleError(ValueError):
    """Raised when a policy bundle cannot be safely interpreted."""


def _read_mapping(path: Path) -> dict[str, Any]:
    try:
        loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise PolicyBundleError(f"policy_bundle_unreadable:{type(exc).__name__}") from exc
    if not isinstance(loaded, dict):
        raise PolicyBundleError("policy_bundle_must_be_mapping")
    return loaded


def load_policy_bundle(path: str | Path | None = None) -> PolicyBundle:
    source = Path(path).resolve() if path is not None else DEFAULT_POLICY_PATH
    if source == LEGACY_POLICY_PATH.resolve() and not source.exists():
        source = DEFAULT_POLICY_PATH
    payload = _read_mapping(source)
    try:
        schema = json.loads(POLICY_SCHEMA_PATH.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        errors = sorted(
            Draft202012Validator(schema).iter_errors(payload),
            key=lambda item: list(item.absolute_path),
        )
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise PolicyBundleError(f"policy_schema_unavailable:{type(exc).__name__}") from exc
    if errors:
        first = errors[0]
        location = ".".join(str(item) for item in first.absolute_path) or "$"
        raise PolicyBundleError(f"policy_schema_invalid:{location}:{first.message}")

    definitions = tuple(
        PolicyDefinition(
            policy_id=str(item["policy_id"]),
            policy_version=str(item["policy_version"]),
            description=str(item["description"]),
            source_type=str(item["source_type"]),
            applicable_action_types=tuple(
                sorted(str(value) for value in item["applicable_action_types"])
            ),
            failure_effect=FailureEffect(str(item["failure_effect"])),
            severity=str(item["severity"]),
            enabled=bool(item.get("enabled", True)),
            thresholds={
                str(key): float(value)
                for key, value in (item.get("thresholds") or {}).items()
            },
            ttl_seconds={
                str(key): int(value)
                for key, value in (item.get("ttl_seconds") or {}).items()
            },
        )
        for item in payload["policies"]
    )
    enabled_ids = [item.policy_id for item in definitions if item.enabled]
    if len(enabled_ids) != len(set(enabled_ids)):
        raise PolicyBundleError("policy_ids_must_be_unique")
    missing_required = sorted(REQUIRED_POLICY_IDS - set(enabled_ids))
    if missing_required:
        raise PolicyBundleError(
            "required_policy_missing_or_disabled:" + ",".join(missing_required)
        )

    return PolicyBundle(
        schema_version=str(payload["schema_version"]),
        bundle_id=str(payload["bundle_id"]),
        policy_version=str(payload["policy_version"]),
        generated_at_policy=str(payload["generated_at_policy"]),
        max_payload_bytes=int(payload["max_payload_bytes"]),
        settings=dict(payload.get("settings") or {}),
        policies=definitions,
        sha256=canonical_sha256(payload),
        source_path=str(source),
    )


__all__ = [
    "DEFAULT_POLICY_PATH",
    "LEGACY_POLICY_PATH",
    "POLICY_SCHEMA_PATH",
    "REQUIRED_POLICY_IDS",
    "PolicyBundleError",
    "load_policy_bundle",
]
