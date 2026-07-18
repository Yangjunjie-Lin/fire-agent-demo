"""Canonical disabled-resource token normalization for ablation experiments."""

from __future__ import annotations

from typing import Any, Iterable


class DisabledResourceTokenError(ValueError):
    """Raised when a disabled resource token is invalid."""


CANONICAL_DISABLED_TOKENS = frozenset(
    {
        "rule_layer",
        "evidence_layer",
        "kg_triples",
        "knowledge_layer",
        "dynamic_state",
    }
)

DISABLED_RESOURCE_ALIASES: dict[str, str] = {
    "4a": "rule_layer",
    "rules": "rule_layer",
    "rule": "rule_layer",
    "rule_layer": "rule_layer",
    "normative_rule_context": "rule_layer",
    "4b": "knowledge_layer",
    "evidence": "evidence_layer",
    "evidence_layer": "evidence_layer",
    "evidence_chunks": "evidence_layer",
    "chunks": "evidence_layer",
    "knowledge_evidence_context": "knowledge_layer",
    "kg": "kg_triples",
    "triples": "kg_triples",
    "kg_triples": "kg_triples",
    "triple": "kg_triples",
    "knowledge": "knowledge_layer",
    "knowledge_layer": "knowledge_layer",
    "4b_evidence": "evidence_layer",
    "4b_triples": "kg_triples",
    "4c": "dynamic_state",
    "dynamic": "dynamic_state",
    "dynamic_state": "dynamic_state",
    "dynamic_snapshot": "dynamic_state",
    "dynamic_layer": "dynamic_state",
    "operational_state_context": "dynamic_state",
}


def normalize_disabled_resource_token(value: Any) -> str:
    """Normalize one disabled-resource token to a canonical token."""
    raw = (
        str(value)
        .strip()
        .lower()
        .replace("-", "_")
        .replace(" ", "_")
    )
    if not raw:
        raise DisabledResourceTokenError("empty disabled resource token")
    canonical = DISABLED_RESOURCE_ALIASES.get(raw, raw)
    if canonical not in CANONICAL_DISABLED_TOKENS:
        raise DisabledResourceTokenError(f"unsupported disabled resource token: {value!r}")
    return canonical


def normalize_disabled_resources(values: Iterable[Any]) -> list[str]:
    """Normalize, deduplicate, and sort disabled resource tokens."""
    normalized = [normalize_disabled_resource_token(item) for item in values]
    return sorted(set(normalized))


def disabled_tokens_affect_rules(tokens: set[str]) -> bool:
    return "rule_layer" in tokens


def disabled_tokens_affect_evidence(tokens: set[str]) -> bool:
    return bool(tokens & {"evidence_layer", "knowledge_layer"})


def disabled_tokens_affect_triples(tokens: set[str]) -> bool:
    return bool(tokens & {"kg_triples", "knowledge_layer"})


def disabled_tokens_suppress_dynamic(tokens: set[str]) -> bool:
    return "dynamic_state" in tokens
