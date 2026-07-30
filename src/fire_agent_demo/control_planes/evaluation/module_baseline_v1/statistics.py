"""Pre-registered paired statistics for module-baseline comparisons."""

from __future__ import annotations

import math
import statistics
from typing import Any, Iterable, Sequence

import numpy as np


BOOTSTRAP_SEED = 202607
BOOTSTRAP_RESAMPLES = 10_000


def bootstrap_mean_ci(
    values: Sequence[float],
    *,
    seed: int = BOOTSTRAP_SEED,
    resamples: int = BOOTSTRAP_RESAMPLES,
) -> tuple[float | None, float | None]:
    if not values:
        return None, None
    array = np.asarray(values, dtype=float)
    rng = np.random.default_rng(seed)
    means: list[float] = []
    for start in range(0, resamples, 256):
        size = min(256, resamples - start)
        indexes = rng.integers(0, len(array), size=(size, len(array)))
        means.extend(np.mean(array[indexes], axis=1).tolist())
    return tuple(float(value) for value in np.quantile(means, [0.025, 0.975]))


def summarize(
    values: Iterable[float | None],
    *,
    total_count: int | None = None,
    threshold: float = 0.7,
    judge_error_count: int = 0,
    instability_count: int = 0,
) -> dict[str, Any]:
    scores = [float(value) for value in values if value is not None]
    total = len(scores) if total_count is None else int(total_count)
    if not scores:
        return {
            "mean": None,
            "median": None,
            "standard_deviation": None,
            "iqr": None,
            "p95": None,
            "pass_rate": None,
            "coverage": 0.0 if total else None,
            "judge_error_count": judge_error_count,
            "instability_count": instability_count,
            "bootstrap_95_ci": [None, None],
            "bootstrap_seed": BOOTSTRAP_SEED,
            "bootstrap_resamples": BOOTSTRAP_RESAMPLES,
            "n": 0,
            "total_count": total,
        }
    q25, q75 = np.quantile(scores, [0.25, 0.75])
    return {
        "mean": statistics.fmean(scores),
        "median": statistics.median(scores),
        "standard_deviation": statistics.pstdev(scores) if len(scores) > 1 else 0.0,
        "iqr": float(q75 - q25),
        "p95": float(np.quantile(scores, 0.95)),
        "pass_rate": sum(value >= threshold for value in scores) / len(scores),
        "coverage": len(scores) / total if total else None,
        "judge_error_count": judge_error_count,
        "instability_count": instability_count,
        "bootstrap_95_ci": list(bootstrap_mean_ci(scores)),
        "bootstrap_seed": BOOTSTRAP_SEED,
        "bootstrap_resamples": BOOTSTRAP_RESAMPLES,
        "n": len(scores),
        "total_count": total,
    }


def _rank_biserial(differences: Sequence[float]) -> float:
    nonzero = [(abs(value), value) for value in differences if value != 0]
    if not nonzero:
        return 0.0
    ordered = sorted(nonzero)
    ranks: list[tuple[float, float]] = []
    index = 0
    while index < len(ordered):
        end = index + 1
        while end < len(ordered) and ordered[end][0] == ordered[index][0]:
            end += 1
        rank = (index + 1 + end) / 2
        ranks.extend((rank, value) for _, value in ordered[index:end])
        index = end
    positive = sum(rank for rank, value in ranks if value > 0)
    negative = sum(rank for rank, value in ranks if value < 0)
    return (positive - negative) / (positive + negative)


def _wilcoxon_p(differences: Sequence[float]) -> float:
    if not differences or all(value == 0 for value in differences):
        return 1.0
    try:
        from scipy.stats import wilcoxon

        result = wilcoxon(differences, zero_method="wilcox", alternative="two-sided")
        return float(result.pvalue)
    except (ImportError, ValueError):
        # Normal approximation fallback keeps the artifact reproducible without SciPy.
        ranked = sorted(abs(value) for value in differences if value)
        n = len(ranked)
        if not n:
            return 1.0
        positive = sum(index + 1 for index, value in enumerate(differences) if value > 0)
        mean = n * (n + 1) / 4
        variance = n * (n + 1) * (2 * n + 1) / 24
        z_value = (positive - mean) / math.sqrt(variance)
        return math.erfc(abs(z_value) / math.sqrt(2))


def holm_adjust(p_values: Sequence[float | None]) -> list[float | None]:
    present = sorted(
        ((index, float(value)) for index, value in enumerate(p_values) if value is not None),
        key=lambda item: item[1],
    )
    adjusted: list[float | None] = [None] * len(p_values)
    running = 0.0
    count = len(present)
    for rank, (index, value) in enumerate(present):
        running = max(running, min(1.0, value * (count - rank)))
        adjusted[index] = running
    return adjusted


def paired_comparisons(
    comparisons: Iterable[tuple[str, Sequence[float], Sequence[float]]],
    *,
    practical_threshold: float = 0.02,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for name, left, right in comparisons:
        if len(left) != len(right):
            raise ValueError(f"{name}: paired samples must have equal length")
        differences = [float(a) - float(b) for a, b in zip(left, right)]
        ci = bootstrap_mean_ci(differences)
        mean_difference = statistics.fmean(differences) if differences else None
        rows.append(
            {
                "comparison": name,
                "paired_n": len(differences),
                "mean_difference": mean_difference,
                "median_difference": statistics.median(differences) if differences else None,
                "bootstrap_95_ci": list(ci),
                "raw_p": _wilcoxon_p(differences),
                "effect_size_rank_biserial": _rank_biserial(differences),
                "practical_threshold": practical_threshold,
            }
        )
    adjusted = holm_adjust([row["raw_p"] for row in rows])
    for row, adjusted_p in zip(rows, adjusted):
        low, high = row["bootstrap_95_ci"]
        excludes_no_effect = bool(
            low is not None
            and high is not None
            and (low > practical_threshold or high < -practical_threshold)
        )
        row["adjusted_p"] = adjusted_p
        row["ci_excludes_no_effect_region"] = excludes_no_effect
        row["significant"] = bool(
            adjusted_p is not None
            and adjusted_p < 0.05
            and row["mean_difference"] is not None
            and abs(row["mean_difference"]) >= practical_threshold
            and excludes_no_effect
        )
    return rows
