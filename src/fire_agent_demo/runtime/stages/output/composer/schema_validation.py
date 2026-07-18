"""Offline strict JSON-Schema validation for M3 runtime artifacts."""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

import jsonschema
from referencing import Registry, Resource
from fire_agent_demo.shared.paths import SCHEMA_ROOT


M3_SCHEMA_ROOT = SCHEMA_ROOT / "composer_final_gate_m3"


@lru_cache(maxsize=8)
def _schema(name: str) -> dict[str, Any]:
    payload = json.loads((M3_SCHEMA_ROOT / name).read_text(encoding="utf-8"))
    return {**payload, "$id": (M3_SCHEMA_ROOT / name).as_uri()}


@lru_cache(maxsize=1)
def _registry() -> Registry:
    registry = Registry()
    for path in sorted(M3_SCHEMA_ROOT.glob("*.json")):
        schema = _schema(path.name)
        registry = registry.with_resource(
            path.as_uri(), Resource.from_contents(schema)
        )
    return registry


def validate_m3_artifact(
    payload: dict[str, Any],
    schema_name: str,
) -> dict[str, Any]:
    schema = _schema(schema_name)
    validator = jsonschema.Draft202012Validator(schema, registry=_registry())
    errors = sorted(
        validator.iter_errors(payload), key=lambda item: list(item.absolute_path)
    )
    return {
        "valid": not errors,
        "error_codes": [
            "schema_invalid:"
            + (".".join(str(value) for value in item.absolute_path) or "$")
            for item in errors[:20]
        ],
        "schema_name": schema_name,
        "real_world_execution_allowed": False,
    }


__all__ = ["M3_SCHEMA_ROOT", "validate_m3_artifact"]
