"""Schema and semantic validation for runtime configs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from fire_agent_demo.shared.config.models import RuntimeConfig
from fire_agent_demo.shared.paths import PROJECT_ROOT

SCHEMA_PATH = (
    PROJECT_ROOT / "schemas" / "runtime_config_v1" / "runtime_config.schema.json"
)

WEIGHT_SUM_TOLERANCE = 1e-6


class RuntimeConfigValidationError(ValueError):
    """Raised when a runtime config fails schema or semantic checks."""


def load_runtime_config_schema() -> dict[str, Any]:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def _sum_close(values: list[float], expected: float = 1.0) -> bool:
    return abs(sum(values) - expected) <= WEIGHT_SUM_TOLERANCE


def validate_runtime_config_dict(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Validate a raw mapping against the Draft 2020-12 schema and weight rules."""
    if not isinstance(payload, Mapping):
        raise RuntimeConfigValidationError("runtime config must be a mapping")

    data = dict(payload)
    schema = load_runtime_config_schema()
    try:
        Draft202012Validator(schema).validate(data)
    except ValidationError as exc:
        raise RuntimeConfigValidationError(str(exc.message)) from exc

    risk = data.get("risk") or {}
    risk_weights = [
        float(risk["life_safety_weight"]),
        float(risk["rule_severity_weight"]),
        float(risk["dynamic_hazard_weight"]),
        float(risk["resource_constraint_weight"]),
    ]
    if not _sum_close(risk_weights):
        raise RuntimeConfigValidationError(
            f"risk weights must sum to 1.0, got {sum(risk_weights)!r}"
        )

    confidence_weights = [
        float(risk["evidence_support_weight"]),
        float(risk["dynamic_state_confidence_weight"]),
        float(risk["freshness_weight"]),
        float(risk["human_confirmation_weight"]),
    ]
    if not _sum_close(confidence_weights):
        raise RuntimeConfigValidationError(
            f"confidence weights must sum to 1.0, got {sum(confidence_weights)!r}"
        )

    low = float(risk["low_threshold"])
    medium = float(risk["medium_threshold"])
    high = float(risk["high_threshold"])
    if not (0.0 <= low < medium < high <= 1.0):
        raise RuntimeConfigValidationError(
            "risk thresholds must satisfy 0 <= low < medium < high <= 1"
        )

    conf_high = float(risk["confidence_high_threshold"])
    conf_medium = float(risk["confidence_medium_threshold"])
    conf_low = float(risk["confidence_low_threshold"])
    if not (0.0 <= conf_low < conf_medium < conf_high <= 1.0):
        raise RuntimeConfigValidationError(
            "confidence thresholds must satisfy 0 <= low < medium < high <= 1"
        )

    return data


def validate_runtime_config(config: RuntimeConfig) -> RuntimeConfig:
    validate_runtime_config_dict(config.to_resolved_dict())
    return config
