"""Canonical JSON and secret-safe hashing for safety decisions."""

from __future__ import annotations

import hashlib
import json
import math
from copy import deepcopy
from dataclasses import asdict, is_dataclass
from enum import Enum
from typing import Any


SECRET_KEY_FRAGMENTS = (
    "api_key",
    "apikey",
    "authorization",
    "credential",
    "password",
    "private_key",
    "secret",
    "token",
)

NON_INTERFERING_KEYS = frozenset(
    {
        "display_text",
        "llm_reasoning",
        "llm_situation_assessment",
        "natural_language_reasoning",
        "deepeval",
        "deepeval_metadata",
        "ui_metadata",
        "ui_only",
    }
)

UNORDERED_SAFETY_COLLECTION_KEYS = frozenset(
    {
        "blocked_actions",
        "confirmations",
        "conflicts_with",
        "evidence",
        "evidence_ids",
        "missing_confirmations",
        "policy_ids",
        "required_confirmations",
        "rule_ids",
        "rules",
        "state_ids",
        "states",
        "supporting_evidence_chunk_ids",
        "supporting_rule_ids",
        "supporting_state_ids",
    }
)

CANONICAL_SAFETY_INPUT_KEYS = (
    "action_catalog",
    "blocked_actions",
    "candidate_actions",
    "decision_envelope",
    "dynamic_state_used",
    "escp_decision",
    "escp_selected_actions",
    "evidence_registry",
    "missing_confirmations",
    "proof_carrying_supports",
    "requires_human_confirmation",
    "risk_assessment",
    "situation_summary",
)


def canonical_safety_input_projection(value: dict[str, Any]) -> dict[str, Any]:
    """Project a canonical handoff onto the exact safety-relevant input surface."""

    agent = value.get("agent_brain") if isinstance(value.get("agent_brain"), dict) else value
    return {
        key: deepcopy(agent.get(key))
        for key in CANONICAL_SAFETY_INPUT_KEYS
    }


def _plain(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value):
        return _plain(asdict(value))
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_plain(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("canonical JSON rejects NaN and Infinity")
    return value


def secret_safe(value: Any) -> Any:
    plain = _plain(value)
    if isinstance(plain, dict):
        result: dict[str, Any] = {}
        for key, item in plain.items():
            normalized = key.lower()
            if any(fragment in normalized for fragment in SECRET_KEY_FRAGMENTS):
                continue
            result[key] = secret_safe(item)
        return result
    if isinstance(plain, list):
        return [secret_safe(item) for item in plain]
    return plain


def unsafe_input_fingerprint_value(value: Any) -> Any:
    """Represent malformed input deterministically without retaining secrets."""

    active: set[int] = set()

    def visit(item: Any, depth: int) -> Any:
        if depth > 64:
            return {"$invalid": "maximum_depth_exceeded"}
        if isinstance(item, float) and not math.isfinite(item):
            return {"$invalid": "non_finite_number", "kind": str(item)}
        if isinstance(item, Enum):
            return item.value
        if item is None or isinstance(item, (str, int, float, bool)):
            return item
        if not isinstance(item, (dict, list, tuple, set, frozenset)):
            return {"$invalid": "non_json_type", "type": type(item).__name__}
        identity = id(item)
        if identity in active:
            return {"$invalid": "recursive_structure"}
        active.add(identity)
        if isinstance(item, dict):
            output: Any = {
                str(key): visit(nested, depth + 1)
                for key, nested in item.items()
                if not any(
                    fragment in str(key).lower()
                    for fragment in SECRET_KEY_FRAGMENTS
                )
            }
        else:
            output = [visit(nested, depth + 1) for nested in item]
            if isinstance(item, (set, frozenset)):
                output = sorted(
                    output,
                    key=lambda nested: json.dumps(nested, sort_keys=True),
                )
        active.remove(identity)
        return output

    return visit(value, 0)


def remove_non_interfering_fields(value: Any) -> Any:
    plain = secret_safe(value)
    if isinstance(plain, dict):
        return {
            key: remove_non_interfering_fields(item)
            for key, item in plain.items()
            if key.lower() not in NON_INTERFERING_KEYS
        }
    if isinstance(plain, list):
        return [remove_non_interfering_fields(item) for item in plain]
    return plain


def normalize_unordered_safety_collections(value: Any, *, parent_key: str = "") -> Any:
    plain = remove_non_interfering_fields(value)
    if isinstance(plain, dict):
        return {
            key: normalize_unordered_safety_collections(item, parent_key=key)
            for key, item in plain.items()
        }
    if isinstance(plain, list):
        normalized = [
            normalize_unordered_safety_collections(item, parent_key=parent_key)
            for item in plain
        ]
        if parent_key in UNORDERED_SAFETY_COLLECTION_KEYS:
            return sorted(normalized, key=canonical_json)
        return normalized
    return plain


def canonical_json(value: Any) -> str:
    return json.dumps(
        secret_safe(value),
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
        sort_keys=True,
    )


def canonical_sha256(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def semantic_equal(left: Any, right: Any) -> bool:
    try:
        return canonical_json(left) == canonical_json(right)
    except (TypeError, ValueError, RecursionError):
        return False


__all__ = [
    "CANONICAL_SAFETY_INPUT_KEYS",
    "NON_INTERFERING_KEYS",
    "SECRET_KEY_FRAGMENTS",
    "UNORDERED_SAFETY_COLLECTION_KEYS",
    "canonical_json",
    "canonical_safety_input_projection",
    "canonical_sha256",
    "normalize_unordered_safety_collections",
    "remove_non_interfering_fields",
    "secret_safe",
    "semantic_equal",
    "unsafe_input_fingerprint_value",
]
