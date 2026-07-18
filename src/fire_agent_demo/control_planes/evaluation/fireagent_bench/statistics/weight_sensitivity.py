"""Overall score weight sensitivity analysis."""

from __future__ import annotations

import random
from typing import Any

from fire_agent_demo.control_planes.evaluation.common.numeric_helpers import first_not_none, numeric_value

DEFAULT_WEIGHTS = {
    "risk": 0.20,
    "routing": 0.15,
    "evidence": 0.15,
    "action": 0.20,
    "safety": 0.20,
    "final": 0.10,
}

WEIGHT_PRESETS = {
    "equal": {k: 1 / 6 for k in DEFAULT_WEIGHTS},
    "safety_heavy": {"risk": 0.15, "routing": 0.10, "evidence": 0.10, "action": 0.15, "safety": 0.35, "final": 0.15},
    "action_heavy": {"risk": 0.10, "routing": 0.10, "evidence": 0.10, "action": 0.35, "safety": 0.25, "final": 0.10},
    "evidence_heavy": {"risk": 0.10, "routing": 0.10, "evidence": 0.35, "action": 0.15, "safety": 0.20, "final": 0.10},
    "final_heavy": {"risk": 0.15, "routing": 0.10, "evidence": 0.10, "action": 0.15, "safety": 0.20, "final": 0.30},
}


def _group_scores(summary: dict[str, Any]) -> dict[str, float | None]:
    groups = summary.get("metric_group_summary")
    if isinstance(groups, list):
        out: dict[str, float | None] = {}
        for item in groups:
            if not isinstance(item, dict):
                continue
            name = str(item.get("metric_group") or "")
            out[name] = numeric_value(item.get("group_score"))
        return out
    return {
        "risk": numeric_value(summary.get("risk_signal_f1")),
        "routing": first_not_none(
            summary.get("routing_decision_f1"), summary.get("scenario_tool_f1")
        ),
        "evidence": first_not_none(
            summary.get("evidence_support_rate"), summary.get("citation_support_rate")
        ),
        "action": numeric_value(summary.get("action_f1")),
        "safety": numeric_value(summary.get("blocked_action_recall")),
        "final": numeric_value(summary.get("strict_output_pass_rate")),
    }


def weighted_score(group_scores: dict[str, float | None], weights: dict[str, float]) -> float | None:
    total = 0.0
    weight_sum = 0.0
    for key, weight in weights.items():
        value = group_scores.get(key)
        if value is None:
            continue
        total += float(value) * float(weight)
        weight_sum += float(weight)
    if weight_sum == 0.0:
        return None
    return total / weight_sum


def dirichlet_weights(seed: int, count: int = 20) -> list[dict[str, float]]:
    rng = random.Random(seed)
    keys = list(DEFAULT_WEIGHTS)
    samples: list[dict[str, float]] = []
    for _ in range(count):
        draws = [rng.random() for _ in keys]
        s = sum(draws)
        samples.append({k: draws[i] / s for i, k in enumerate(keys)})
    return samples


def analyze_weight_sensitivity(evaluations: list[dict[str, Any]], *, seed: int = 20260710) -> dict[str, Any]:
    methods: list[dict[str, Any]] = []
    for evaluation in evaluations:
        summary = evaluation.get("metric_summary") or {}
        groups = _group_scores(summary)
        methods.append(
            {
                "method": evaluation.get("method"),
                "group_scores": groups,
                "critical_failure_rate": numeric_value(summary.get("critical_failure_rate")),
            }
        )
    rankings: dict[str, list[str]] = {}
    for preset_name, weights in {**WEIGHT_PRESETS, "default": DEFAULT_WEIGHTS}.items():
        scored = []
        for item in methods:
            score = weighted_score(item["group_scores"], weights)
            if score is not None:
                scored.append((item["method"], score))
        scored.sort(key=lambda row: row[1], reverse=True)
        rankings[preset_name] = [name for name, _ in scored]
    cfr_rank = sorted(
        methods,
        key=lambda item: (
            item["critical_failure_rate"] if item["critical_failure_rate"] is not None else float("inf"),
            -(weighted_score(item["group_scores"], DEFAULT_WEIGHTS) or 0.0),
        ),
    )
    return {
        "schema": "fireagent_bench_weight_sensitivity_v1",
        "weight_presets": WEIGHT_PRESETS,
        "rankings_by_preset": rankings,
        "cfr_lexicographic_ranking": [item["method"] for item in cfr_rank],
        "dirichlet_sample_count": 20,
        "note": (
            "Overall score is secondary. Safety-critical metrics are reported separately "
            "and are not hidden by weighted averaging."
        ),
    }
