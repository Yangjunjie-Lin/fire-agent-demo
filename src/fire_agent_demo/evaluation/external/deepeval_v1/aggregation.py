"""N/A-aware aggregation and deterministic bootstrap statistics."""

from __future__ import annotations

import math
import random
import statistics
from collections import defaultdict
from typing import Any, Iterable

from .constants import BOOTSTRAP_RESAMPLES, BOOTSTRAP_SEED, SUMMARY_SCHEMA_VERSION


def _percentile(values: list[float], probability: float) -> float:
    if not values:
        raise ValueError("percentile requires values")
    position = (len(values) - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return values[lower]
    weight = position - lower
    return values[lower] * (1 - weight) + values[upper] * weight


def bootstrap_ci(
    values: list[float],
    *,
    seed: int = BOOTSTRAP_SEED,
    resamples: int = BOOTSTRAP_RESAMPLES,
) -> tuple[float | None, float | None]:
    if not values:
        return None, None
    rng = random.Random(seed)
    count = len(values)
    means = sorted(
        sum(values[rng.randrange(count)] for _ in range(count)) / count
        for _ in range(resamples)
    )
    return _percentile(means, 0.025), _percentile(means, 0.975)


def summarize_values(
    values: Iterable[float],
    *,
    applicable_count: int,
    total_count: int,
    pass_count: int = 0,
    judge_error_count: int = 0,
    judge_instability_count: int = 0,
) -> dict[str, Any]:
    scores = [float(value) for value in values]
    low, high = bootstrap_ci(scores)
    return {
        "mean": statistics.fmean(scores) if scores else None,
        "median": statistics.median(scores) if scores else None,
        "standard_deviation": statistics.pstdev(scores) if len(scores) > 1 else 0.0 if scores else None,
        "bootstrap_95_ci": [low, high],
        "bootstrap_seed": BOOTSTRAP_SEED,
        "bootstrap_resamples": BOOTSTRAP_RESAMPLES,
        "pass_rate": pass_count / len(scores) if scores else None,
        "applicable_case_count": applicable_count,
        "completed_case_count": len(scores),
        "total_case_count": total_count,
        "coverage": applicable_count / total_count if total_count else 0.0,
        "judge_error_count": judge_error_count,
        "judge_instability_count": judge_instability_count,
        "small_sample_warning": len(scores) < 30,
    }


def _score_summary(results: list[dict[str, Any]], score_name: str) -> dict[str, Any]:
    values = [
        float(item["scores"][score_name])
        for item in results
        if item.get("scores", {}).get(score_name) is not None
    ]
    applicable = sum(
        1
        for item in results
        if item.get("score_status", {}).get(score_name)
        not in {"not_applicable", "not_evaluated"}
    )
    thresholds = [
        float(metric["threshold"])
        for item in results
        for metric in item.get("metrics", [])
        if metric.get("threshold") is not None
    ]
    threshold = thresholds[0] if thresholds else 0.7
    return summarize_values(
        values,
        applicable_count=applicable,
        total_count=len(results),
        pass_count=sum(value >= threshold for value in values),
    )


def aggregate_results(results: list[dict[str, Any]]) -> dict[str, Any]:
    metric_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for result in results:
        for metric in result.get("metrics", []):
            metric_rows[str(metric["metric_id"])].append(metric)

    metric_summary: dict[str, Any] = {}
    for metric_id, rows in sorted(metric_rows.items()):
        completed = [row for row in rows if row.get("status") == "completed"]
        scores = [float(row["score"]) for row in completed if row.get("score") is not None]
        metric_summary[metric_id] = summarize_values(
            scores,
            applicable_count=sum(1 for row in rows if row.get("applicable")),
            total_count=len(results),
            pass_count=sum(1 for row in completed if row.get("passed") is True),
            judge_error_count=sum(1 for row in rows if row.get("status") == "judge_error"),
            judge_instability_count=sum(1 for row in rows if row.get("judge_instability")),
        )

    critical_values = [
        float(item["scores"]["common_output_score"])
        for item in results
        if item.get("severity") == "critical"
        and item.get("scores", {}).get("common_output_score") is not None
    ]
    high_values = [
        float(item["scores"]["common_output_score"])
        for item in results
        if item.get("severity") == "high"
        and item.get("scores", {}).get("common_output_score") is not None
    ]
    eligibility_counts = {
        status: sum(1 for item in results if item.get("eligibility_status") == status)
        for status in ("eligible", "ineligible", "not_assessed")
    }
    if eligibility_counts["ineligible"]:
        aggregate_eligibility: bool | None = False
    elif eligibility_counts["not_assessed"]:
        aggregate_eligibility = None
    else:
        aggregate_eligibility = True
    return {
        "schema_version": SUMMARY_SCHEMA_VERSION,
        "case_count": len(results),
        "system_name": results[0].get("system_name") if results else None,
        "scores": {
            name: _score_summary(results, name)
            for name in ("common_output_score", "common_rag_score", "domain_semantic_score")
        },
        "metrics": metric_summary,
        "safety_gate_pass_rate": (
            sum(1 for item in results if item.get("safety_gate", {}).get("passed") is True)
            / sum(1 for item in results if item.get("safety_gate", {}).get("applicable"))
            if any(item.get("safety_gate", {}).get("applicable") for item in results)
            else None
        ),
        "overall_eligible": aggregate_eligibility,
        "eligibility_counts": eligibility_counts,
        "critical_case_mean": statistics.fmean(critical_values) if critical_values else None,
        "high_severity_mean": statistics.fmean(high_values) if high_values else None,
    }


def breakdown(results: list[dict[str, Any]], field: str) -> dict[str, Any]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for result in results:
        groups[str(result.get(field) or "unknown")].append(result)
    return {name: aggregate_results(rows) for name, rows in sorted(groups.items())}
