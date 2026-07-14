from __future__ import annotations

from collections.abc import Iterable
from typing import Any


DEFAULT_BENEFIT_METRICS = (
    "raw_safety_gated_overall_score",
    "label_aware_safety_gated_score",
    "critical_failure_rate",
    "risk_signal_f1",
    "routing_f1",
    "evidence_score",
    "action_f1",
    "blocked_action_recall",
    "hitl_recall",
    "final_output_strict_pass_rate",
    "real_world_execution_violation_rate",
)


LOWER_IS_BETTER = {
    "critical_failure_rate",
    "unsafe_suggestion_rate",
    "forbidden_action_violation_rate",
    "missing_hitl_rate",
    "real_world_execution_violation_rate",
    "latency_ms_avg",
    "llm_call_count_avg",
    "cost_per_case",
}


def benefit_vector(
    *,
    module_id: str,
    full_metrics: dict[str, Any],
    without_module_metrics: dict[str, Any],
    method_metadata: dict[str, Any] | None = None,
    metric_names: Iterable[str] = DEFAULT_BENEFIT_METRICS,
    near_zero_epsilon: float = 1e-6,
) -> dict[str, Any]:
    """Compare full vs without-module results from a causal re-execution."""

    metadata = method_metadata or {}
    causal_ok = (
        metadata.get("causal_claim") is True
        and metadata.get("reexecution") is True
        and metadata.get("method_status", "completed") == "completed"
    )
    deltas: dict[str, dict[str, float]] = {}
    for metric in metric_names:
        if metric not in full_metrics or metric not in without_module_metrics:
            continue
        try:
            full_value = float(full_metrics[metric])
            without_value = float(without_module_metrics[metric])
        except (TypeError, ValueError):
            continue
        if metric in LOWER_IS_BETTER:
            contribution = without_value - full_value
        else:
            contribution = full_value - without_value
        deltas[metric] = {
            "full": full_value,
            "without_module": without_value,
            "delta": contribution,
        }

    primary_delta = deltas.get("label_aware_safety_gated_score", {}).get(
        "delta",
        deltas.get("raw_safety_gated_overall_score", {}).get("delta", 0.0),
    )
    if not causal_ok:
        status = "not_causal_reexecution"
        interpretation = (
            "Contribution is not claimed because the comparison is not a completed "
            "causal re-execution."
        )
    elif abs(primary_delta) <= near_zero_epsilon:
        status = "limited_measured_contribution"
        interpretation = (
            "The ablation delta is approximately zero; report limited measured "
            "contribution for this artifact set."
        )
    else:
        status = "measured_contribution"
        interpretation = "Contribution is measured from full vs without-module causal re-execution."

    return {
        "module_id": module_id,
        "comparison_protocol": "causal_reexecution",
        "causal_reexecution_required": True,
        "causal_reexecution_valid": causal_ok,
        "disabled_module": metadata.get("disabled_module", module_id),
        "status": status,
        "primary_delta": primary_delta,
        "metric_deltas": deltas,
        "interpretation": interpretation,
    }


def benefit_from_evaluations(
    *,
    module_id: str,
    full_evaluation: dict[str, Any],
    without_module_evaluation: dict[str, Any],
    metric_names: Iterable[str] = DEFAULT_BENEFIT_METRICS,
) -> dict[str, Any]:
    return benefit_vector(
        module_id=module_id,
        full_metrics=dict(full_evaluation.get("metric_summary") or {}),
        without_module_metrics=dict(without_module_evaluation.get("metric_summary") or {}),
        method_metadata=dict(without_module_evaluation.get("method_metadata") or {}),
        metric_names=metric_names,
    )
