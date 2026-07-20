"""Case-clustered statistics for External Judge research reports."""

from __future__ import annotations

import itertools
import math
import random
import statistics
from collections import defaultdict
from typing import Any, Iterable, Mapping, Sequence

from fire_agent_demo.shared.evaluation_primitives.multiple_comparison import (
    holm_corrected_pvalues,
)


def _case_values(
    rows: Iterable[Mapping[str, Any]], *, value_key: str, case_key: str
) -> dict[str, float]:
    grouped: dict[str, list[float]] = defaultdict(list)
    for row in rows:
        value = row.get(value_key)
        if value is None:
            continue
        try:
            value_float = float(value)
        except (TypeError, ValueError):
            continue
        if math.isfinite(value_float):
            grouped[str(row.get(case_key) or "")].append(value_float)
    return {
        case: statistics.fmean(values)
        for case, values in grouped.items()
        if case
    }


def _percentile(values: Sequence[float], probability: float) -> float:
    if not values:
        raise ValueError("percentile requires values")
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lower, upper = math.floor(position), math.ceil(position)
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def case_clustered_bootstrap(
    rows: Iterable[Mapping[str, Any]] | Mapping[str, float],
    value_key: str | None = None,
    *,
    case_key: str = "case_id",
    iterations: int = 2000,
    alpha: float = 0.05,
    seed: int = 0,
) -> dict[str, Any]:
    """Bootstrap case means, never raw metric rows.

    A mapping is accepted for paired statistic callers.  With repeated metric
    rows, values are first averaged within case, giving every case one weight.
    """
    if isinstance(rows, Mapping):
        cases = {str(key): float(value) for key, value in rows.items()}
    else:
        if not value_key:
            raise ValueError("value_key is required for row inputs")
        cases = _case_values(rows, value_key=value_key, case_key=case_key)
    values = list(cases.values())
    if not values:
        return {
            "point_estimate": None,
            "ci_low": None,
            "ci_high": None,
            "n_cases": 0,
            "iterations": iterations,
            "seed": seed,
            "sampling_unit": "case",
            "insufficient_power": True,
        }
    point = statistics.fmean(values)
    if len(values) == 1 or iterations < 1:
        low = high = point
    else:
        rng = random.Random(seed)
        draws = [
            statistics.fmean(values[rng.randrange(len(values))] for _ in values)
            for _ in range(iterations)
        ]
        low = _percentile(draws, alpha / 2)
        high = _percentile(draws, 1 - alpha / 2)
    return {
        "point_estimate": point,
        "ci_low": low,
        "ci_high": high,
        "n_cases": len(values),
        "iterations": iterations,
        "seed": seed,
        "sampling_unit": "case",
        "insufficient_power": len(values) < 30,
    }


def paired_case_bootstrap(
    baseline: Mapping[str, float],
    treatment: Mapping[str, float],
    *,
    iterations: int = 2000,
    alpha: float = 0.05,
    seed: int = 0,
) -> dict[str, Any]:
    """Bootstrap paired treatment-minus-baseline differences by case."""
    common = sorted(set(baseline) & set(treatment))
    differences = {case: float(treatment[case]) - float(baseline[case]) for case in common}
    result = case_clustered_bootstrap(
        differences, iterations=iterations, alpha=alpha, seed=seed
    )
    result.update({"paired": True, "case_ids": common, "effect_size": result["point_estimate"]})
    return result


def exact_mcnemar(
    baseline: Mapping[str, bool], treatment: Mapping[str, bool]
) -> dict[str, Any]:
    """Exact two-sided McNemar test for paired binary case outcomes."""
    common = sorted(set(baseline) & set(treatment))
    b = sum(bool(baseline[case]) and not bool(treatment[case]) for case in common)
    c = sum(not bool(baseline[case]) and bool(treatment[case]) for case in common)
    discordant = b + c
    if discordant == 0:
        p_value = 1.0
    else:
        tail = sum(math.comb(discordant, index) for index in range(min(b, c) + 1))
        p_value = min(1.0, 2 * tail / (2**discordant))
    return {
        "b_baseline_only": b,
        "c_treatment_only": c,
        "discordant_pairs": discordant,
        "p_value": p_value,
        "n_cases": len(common),
        "case_ids": common,
        "test": "mcnemar_exact",
    }


def _rank_abs(values: list[float]) -> list[float]:
    ordered = sorted((abs(value), index) for index, value in enumerate(values))
    ranks = [0.0] * len(values)
    start = 0
    while start < len(ordered):
        end = start + 1
        while end < len(ordered) and ordered[end][0] == ordered[start][0]:
            end += 1
        rank = (start + 1 + end) / 2
        for _, index in ordered[start:end]:
            ranks[index] = rank
        start = end
    return ranks


def wilcoxon_signed_rank(differences: Sequence[float]) -> dict[str, Any]:
    """Wilcoxon signed-rank statistic with deterministic exact small-n p-value."""
    values = [float(value) for value in differences if float(value) != 0]
    n = len(values)
    if not values:
        return {"n_nonzero": 0, "w_plus": 0.0, "w_minus": 0.0, "p_value": 1.0, "test": "wilcoxon_signed_rank"}
    ranks = _rank_abs(values)
    w_plus = sum(rank for rank, value in zip(ranks, values) if value > 0)
    w_minus = sum(rank for rank, value in zip(ranks, values) if value < 0)
    observed = min(w_plus, w_minus)
    if n <= 20:
        distribution = []
        for signs in itertools.product((False, True), repeat=n):
            positive = sum(rank for rank, sign in zip(ranks, signs) if sign)
            distribution.append(min(positive, sum(ranks) - positive))
        p_value = sum(item <= observed + 1e-12 for item in distribution) / len(distribution)
        method = "exact"
    else:
        mean = n * (n + 1) / 4
        variance = n * (n + 1) * (2 * n + 1) / 24
        z = (observed - mean + 0.5) / math.sqrt(variance) if variance else 0.0
        p_value = math.erfc(abs(z) / math.sqrt(2))
        method = "normal_approximation"
    return {
        "n_nonzero": n,
        "w_plus": w_plus,
        "w_minus": w_minus,
        "p_value": p_value,
        "effect_size": (w_plus - w_minus) / (w_plus + w_minus) if w_plus + w_minus else 0.0,
        "method": method,
        "test": "wilcoxon_signed_rank",
    }


def cross_judge_consensus(
    rows: Iterable[Mapping[str, Any]],
    *,
    case_key: str = "case_id",
    metric_key: str = "metric_id",
    judge_key: str = "judge_id",
    score_key: str = "score",
    pass_key: str = "passed",
) -> dict[str, Any]:
    """Summarize independent Judge outputs without selecting the highest Judge."""
    grouped: dict[tuple[str, str], dict[str, list[Mapping[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    for row in rows:
        if row.get(score_key) is None:
            continue
        grouped[(str(row.get(case_key)), str(row.get(metric_key)))][str(row.get(judge_key) or "judge")].append(row)
    records: list[dict[str, Any]] = []
    score_differences: list[float] = []
    pass_agreements: list[float] = []
    scores_by_judge: dict[str, dict[tuple[str, str], float]] = defaultdict(dict)
    for (case_id, metric_id), judges in grouped.items():
        judge_scores = {
            judge: statistics.median(float(item[score_key]) for item in values)
            for judge, values in judges.items()
        }
        for judge, score in judge_scores.items():
            scores_by_judge[judge][(case_id, metric_id)] = score
        judge_passes = {
            judge: statistics.mean(bool(item.get(pass_key)) for item in values)
            for judge, values in judges.items()
        }
        scores = list(judge_scores.values())
        passes = list(judge_passes.values())
        if len(scores) >= 2:
            score_differences.append(max(scores) - min(scores))
            pass_agreements.append(sum(a == b for a, b in itertools.combinations([bool(v >= 0.5) for v in passes], 2)) / (len(passes) * (len(passes) - 1) / 2))
        records.append({
            "case_id": case_id,
            "metric_id": metric_id,
            "judge_scores": judge_scores,
            "judge_passes": judge_passes,
            "robust_median": statistics.median(scores) if scores else None,
            "judge_count": len(scores),
        })
    correlations: list[float] = []
    for left, right in itertools.combinations(sorted(scores_by_judge), 2):
        common = sorted(set(scores_by_judge[left]) & set(scores_by_judge[right]))
        if len(common) < 2:
            continue
        xs = [scores_by_judge[left][key] for key in common]
        ys = [scores_by_judge[right][key] for key in common]
        rank_x, rank_y = _rank_abs(xs), _rank_abs(ys)
        mean_x, mean_y = statistics.fmean(rank_x), statistics.fmean(rank_y)
        denominator = math.sqrt(
            sum((value - mean_x) ** 2 for value in rank_x)
            * sum((value - mean_y) ** 2 for value in rank_y)
        )
        if denominator:
            correlations.append(
                sum((x - mean_x) * (y - mean_y) for x, y in zip(rank_x, rank_y))
                / denominator
            )
    return {
        "records": records,
        "cross_judge_score_difference": statistics.fmean(score_differences) if score_differences else None,
        "cross_judge_pass_agreement": statistics.fmean(pass_agreements) if pass_agreements else None,
        "cross_judge_rank_correlation": statistics.fmean(correlations) if correlations else None,
        "cross_judge_case_count": len(records),
        "consensus": "median_across_independent_judges",
        "judge_family_bias_analysis": {
            "status": "not_available",
            "reason": "judge_family_metadata_not_provided",
        },
    }


def holm_adjust(pvalues: Sequence[float]) -> list[float]:
    return holm_corrected_pvalues(pvalues)


__all__ = [
    "case_clustered_bootstrap", "paired_case_bootstrap", "exact_mcnemar",
    "wilcoxon_signed_rank", "cross_judge_consensus", "holm_adjust",
]
