"""Pre-registered paired statistics with deterministic bootstrap and Holm correction."""

from __future__ import annotations

from math import erf, sqrt
import random
from statistics import median
from typing import Iterable, Sequence


def bootstrap_ci(values: Sequence[float], *, repeats: int = 2000, seed: int = 10_031) -> tuple[float, float]:
    if not values:
        return (0.0, 0.0)
    try:
        import numpy as np

        array = np.asarray(tuple(float(value) for value in values), dtype=float)
        rng = np.random.default_rng(seed)
        # Process in bounded chunks to keep memory stable for full_internal.
        chunk_size = max(1, min(256, repeats))
        medians = []
        for start in range(0, max(1, repeats), chunk_size):
            size = min(chunk_size, max(1, repeats) - start)
            indices = rng.integers(0, len(array), size=(size, len(array)))
            medians.extend(np.median(array[indices], axis=1).tolist())
        medians.sort()
        return (float(medians[int(0.025 * (len(medians) - 1))]), float(medians[int(0.975 * (len(medians) - 1))]))
    except Exception:
        pass
    rng = random.Random(seed)
    samples = [median(rng.choice(tuple(values)) for _ in values) for _ in range(max(1, repeats))]
    samples.sort()
    return (float(samples[int(0.025 * (len(samples) - 1))]), float(samples[int(0.975 * (len(samples) - 1))]))


def _normal_two_sided(z: float) -> float:
    return 2.0 * (1.0 - 0.5 * (1.0 + erf(abs(z) / sqrt(2.0))))


def wilcoxon_signed_rank(left: Sequence[float], right: Sequence[float]) -> float | None:
    if len(left) != len(right):
        raise ValueError("paired samples must have equal length")
    differences = [float(a) - float(b) for a, b in zip(left, right)]
    nonzero = [(abs(value), value) for value in differences if value]
    if not nonzero:
        return 1.0
    ordered = sorted(nonzero, key=lambda item: item[0])
    ranks: list[tuple[float, float]] = []
    index = 0
    while index < len(ordered):
        end = index + 1
        while end < len(ordered) and ordered[end][0] == ordered[index][0]:
            end += 1
        rank = (index + 1 + end) / 2.0
        ranks.extend((rank, value) for _, value in ordered[index:end])
        index = end
    w_plus = sum(rank for rank, value in ranks if value > 0)
    w_minus = sum(rank for rank, value in ranks if value < 0)
    n = len(ranks)
    mean = n * (n + 1) / 4.0
    variance = n * (n + 1) * (2 * n + 1) / 24.0
    if variance == 0:
        return 1.0
    return _normal_two_sided((min(w_plus, w_minus) - mean) / sqrt(variance))


def holm_correction(p_values: Sequence[float | None]) -> list[float | None]:
    present = sorted(((index, float(value)) for index, value in enumerate(p_values) if value is not None), key=lambda item: item[1])
    adjusted: list[float | None] = [None] * len(p_values)
    running = 0.0
    for rank, (index, value) in enumerate(present):
        running = max(running, min(1.0, value * (len(present) - rank)))
        adjusted[index] = running
    return adjusted


def rank_biserial(left: Sequence[float], right: Sequence[float]) -> float:
    differences = [float(a) - float(b) for a, b in zip(left, right) if float(a) != float(b)]
    if not differences:
        return 0.0
    return (sum(1 if value > 0 else -1 for value in differences)) / len(differences)


def paired_analysis(left: Sequence[float], right: Sequence[float], *, practical_threshold: float = 0.0) -> dict[str, float | int | bool | list[float]]:
    if len(left) != len(right):
        raise ValueError("paired samples must have equal length")
    differences = [float(a) - float(b) for a, b in zip(left, right)]
    p = wilcoxon_signed_rank(left, right)
    ci = bootstrap_ci(differences)
    effect = rank_biserial(left, right)
    median_difference = median(differences) if differences else 0.0
    adjusted = holm_correction([p])[0]
    excludes_zero = ci[0] > 0 or ci[1] < 0
    significant = bool(adjusted is not None and adjusted < 0.05 and abs(median_difference) >= practical_threshold and excludes_zero)
    return {"n": len(left), "raw_p": p, "adjusted_p": adjusted, "median_difference": median_difference, "effect_size": effect, "ci_95": list(ci), "practical_threshold": practical_threshold, "significant": significant, "differences": differences}


def aggregate_paired(comparisons: Iterable[tuple[str, Sequence[float], Sequence[float]]], *, practical_threshold: float = 0.0) -> list[dict[str, object]]:
    values = [(name, paired_analysis(left, right, practical_threshold=practical_threshold)) for name, left, right in comparisons]
    adjusted = holm_correction([analysis["raw_p"] for _, analysis in values])
    result = []
    for (name, analysis), p_value in zip(values, adjusted):
        result.append({"comparison": name, **analysis, "adjusted_p": p_value, "significant": bool(p_value is not None and p_value < 0.05 and analysis["significant"])})
    return result


__all__ = ["aggregate_paired", "bootstrap_ci", "holm_correction", "paired_analysis", "rank_biserial", "wilcoxon_signed_rank"]
