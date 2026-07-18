"""Canonical trace layer keys and legacy alias helpers for FireAgent-Bench v1."""

from __future__ import annotations

from typing import Any

LEGACY_TRACE_ALIASES: dict[str, str] = {
    "rule_filter_4a": "rule_evidence_layer",
    "evidence_4b": "knowledge_evidence_layer",
    "dynamic_state_4c": "dynamic_state_layer",
}

CANONICAL_TRACE_LAYERS = tuple(LEGACY_TRACE_ALIASES.values())


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def get_trace_layer(trace: dict[str, Any], layer: str) -> dict[str, Any]:
    """Return a canonical trace layer, falling back to legacy keys when needed."""

    payload = _dict(trace)
    canonical = _dict(payload.get(layer))
    if canonical:
        return canonical
    for legacy, mapped in LEGACY_TRACE_ALIASES.items():
        if mapped == layer:
            return _dict(payload.get(legacy))
    return {}


def iter_trace_layers(trace: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Yield canonical trace layers for asset validation and diagnostics."""

    return [(layer, get_trace_layer(trace, layer)) for layer in CANONICAL_TRACE_LAYERS]
