"""Stable selection of the highest-scoring non-disqualified ESCP plan."""

from __future__ import annotations

from typing import Any


def select_plan(plans: list[dict[str, Any]]) -> dict[str, Any] | None:
    eligible = [item for item in plans if not item.get("disqualification_reasons")]
    if not eligible:
        return None
    return sorted(
        eligible,
        key=lambda item: (
            item.get("strategy") != "confirmation_gate_only",
            -float(item.get("total_score") or 0.0),
            float(item.get("unsupported_action_penalty") or 0.0),
            float(item.get("uncertainty_penalty") or 0.0),
            sum(1 for action in item.get("action_metadata", []) if action.get("high_risk") or action.get("critical")),
            float((item.get("estimated_cost") or {}).get("action_count") or 0.0),
            str(item.get("plan_id") or ""),
        ),
    )[0]


__all__ = ["select_plan"]
