"""Versioned presentation/release policy loading for Proof-Carrying Output."""

from __future__ import annotations

from copy import deepcopy
from functools import lru_cache
from pathlib import Path
from typing import Any

import jsonschema
import yaml

from fire_agent_demo.runtime.stages.safety.checker.serialization import canonical_sha256
from fire_agent_demo.shared.paths import CONFIG_ROOT, SCHEMA_ROOT


DEFAULT_POLICY_PATH = (
    CONFIG_ROOT / "runtime" / "stages" / "output_release_policy_v3.yaml"
)
LEGACY_POLICY_PATH = (
    CONFIG_ROOT / "composition" / "composer_final_gate_m3_v1.yaml"
)
POLICY_SCHEMA_PATH = (
    SCHEMA_ROOT / "runtime" / "output" / "composer_policy.schema.json"
)


@lru_cache(maxsize=1)
def _load_default() -> dict[str, Any]:
    payload = yaml.safe_load(DEFAULT_POLICY_PATH.read_text(encoding="utf-8"))
    schema = __import__("json").loads(POLICY_SCHEMA_PATH.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(schema).validate(payload)
    result = deepcopy(payload)
    result["policy_bundle_sha256"] = canonical_sha256(payload)
    return result


def load_composer_policy(
    path: str | Path | None = None,
) -> dict[str, Any]:
    """Load a closed policy bundle; invalid or unavailable policy raises."""

    if path is None:
        return deepcopy(_load_default())
    policy_path = Path(path).resolve()
    if policy_path == LEGACY_POLICY_PATH.resolve() and not policy_path.exists():
        policy_path = DEFAULT_POLICY_PATH
    payload = yaml.safe_load(policy_path.read_text(encoding="utf-8"))
    schema = __import__("json").loads(POLICY_SCHEMA_PATH.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(schema).validate(payload)
    result = deepcopy(payload)
    result["policy_bundle_sha256"] = canonical_sha256(payload)
    return result


__all__ = [
    "DEFAULT_POLICY_PATH",
    "LEGACY_POLICY_PATH",
    "POLICY_SCHEMA_PATH",
    "load_composer_policy",
]
