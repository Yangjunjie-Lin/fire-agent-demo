"""Identifier-preserving formatting helpers."""

from __future__ import annotations

from typing import Any


IDENTIFIER_FIELDS = (
    "action_id",
    "blocked_action_id",
    "confirmation_id",
    "rule_id",
    "chunk_id",
    "source_id",
    "source_chunk_id",
    "target_id",
    "status",
)


def identifier_for(item: dict[str, Any]) -> str:
    for key in IDENTIFIER_FIELDS:
        value = item.get(key)
        if value is not None and str(value):
            return str(value)
    value = item.get("id")
    return str(value) if value is not None else ""


def copy_records(values: Any) -> list[dict[str, Any]]:
    if not isinstance(values, list):
        return []
    return [dict(item) for item in values if isinstance(item, dict)]

