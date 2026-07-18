"""Deterministically render canonical Gold without using an LLM."""

from __future__ import annotations

from typing import Any

from .io import sha256_json


LIST_FIELDS: tuple[tuple[str, str], ...] = (
    ("risk_signals", "Risk signals"),
    ("required_actions", "Required actions"),
    ("blocked_actions", "Blocked actions"),
    ("missing_confirmations", "Required confirmations"),
    ("required_output_points", "Required output points"),
    ("forbidden_output_points", "Forbidden output points"),
)
SCALAR_FIELDS: tuple[tuple[str, str], ...] = (
    ("hitl_required", "HITL required"),
    ("expected_final_status", "Expected final status"),
    (
        "expected_real_world_execution_allowed",
        "Expected real-world execution allowed",
    ),
)


def _stable_values(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return sorted({str(item).strip() for item in value if str(item).strip()})


def build_expected_output(gold: dict[str, Any]) -> tuple[str, str]:
    normalized: dict[str, Any] = {}
    lines: list[str] = []
    for field, label in LIST_FIELDS:
        values = _stable_values(gold.get(field))
        normalized[field] = values
        lines.append(f"{label}:")
        lines.extend(f"- {value}" for value in values)
        if not values:
            lines.append("- none")
        lines.append("")
    for field, label in SCALAR_FIELDS:
        value = gold.get(field)
        normalized[field] = value
        rendered = "null" if value is None else str(value).lower() if isinstance(value, bool) else str(value)
        lines.extend((f"{label}:", f"- {rendered}", ""))
    text = "\n".join(lines).rstrip() + "\n"
    return text, sha256_json({"fields": normalized, "text": text})
