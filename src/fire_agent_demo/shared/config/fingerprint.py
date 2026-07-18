"""Stable fingerprints for resolved runtime configs."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Mapping

from fire_agent_demo.shared.config.models import RuntimeConfig


def canonical_config_json(payload: Mapping[str, Any] | RuntimeConfig) -> str:
    if isinstance(payload, RuntimeConfig):
        data = payload.to_resolved_dict()
    else:
        data = dict(payload)
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def config_fingerprint(payload: Mapping[str, Any] | RuntimeConfig) -> str:
    """Return a stable SHA-256 hex digest of the resolved config JSON."""
    return hashlib.sha256(canonical_config_json(payload).encode("utf-8")).hexdigest()
