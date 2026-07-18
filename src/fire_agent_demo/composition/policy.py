"""Versioned, schema-validated Composer + Final Gate M3 policy loading."""

from __future__ import annotations

from copy import deepcopy
from functools import lru_cache
from pathlib import Path
from typing import Any

import jsonschema
import yaml

from fire_agent_demo.agent.safety.serialization import canonical_sha256


REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_POLICY_PATH = (
    REPOSITORY_ROOT / "configs" / "composition" / "composer_final_gate_m3_v1.yaml"
)
POLICY_SCHEMA_PATH = (
    REPOSITORY_ROOT
    / "schemas"
    / "composer_final_gate_m3"
    / "composer_policy.schema.json"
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
    policy_path = Path(path)
    payload = yaml.safe_load(policy_path.read_text(encoding="utf-8"))
    schema = __import__("json").loads(POLICY_SCHEMA_PATH.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(schema).validate(payload)
    result = deepcopy(payload)
    result["policy_bundle_sha256"] = canonical_sha256(payload)
    return result


__all__ = ["DEFAULT_POLICY_PATH", "POLICY_SCHEMA_PATH", "load_composer_policy"]
