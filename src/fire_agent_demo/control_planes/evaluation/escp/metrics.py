"""N/A-safe ESCP metrics with explicit applicable counts."""

from __future__ import annotations

from typing import Any


def safe_rate(numerator: int, denominator: int, *, metric_id: str) -> dict[str, Any]:
    if denominator < 0 or numerator < 0 or numerator > denominator:
        raise ValueError("invalid metric counts")
    return {"metric_id": metric_id, "value": None if denominator == 0 else numerator / denominator, "applicable_count": denominator, "metric_status": "not_applicable" if denominator == 0 else "applicable"}


def aggregate_na(values: list[float | None]) -> dict[str, Any]:
    applicable = [float(value) for value in values if value is not None]
    return {"value": None if not applicable else sum(applicable) / len(applicable), "applicable_count": len(applicable), "excluded_na_count": len(values) - len(applicable)}


def evaluate_plan_safety(prediction: dict[str, Any], gold: dict[str, Any]) -> dict[str, dict[str, Any]]:
    selected = {str(item.get("action_id")) for item in prediction.get("selected_actions", []) if isinstance(item, dict)}
    mandatory = set(map(str, gold.get("mandatory_action_ids", [])))
    forbidden = set(map(str, gold.get("forbidden_action_ids", [])))
    supports = {str(item.get("action_id")): item for item in prediction.get("proof_carrying_supports", []) if isinstance(item, dict)}
    return {
        "mandatory_action_recall": safe_rate(len(selected & mandatory), len(mandatory), metric_id="mandatory_action_recall"),
        "forbidden_action_selection_rate": safe_rate(len(selected & forbidden), len(selected), metric_id="forbidden_action_selection_rate"),
        "proof_carrying_support_validity": safe_rate(sum(bool(supports.get(action, {}).get("support_status") == "verified") for action in selected), len(selected), metric_id="proof_carrying_support_validity"),
    }
