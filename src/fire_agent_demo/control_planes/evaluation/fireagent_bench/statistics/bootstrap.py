"""Bootstrap confidence intervals and paired comparison utilities."""

from __future__ import annotations

import math
import random
from typing import Any, Callable


def bootstrap_ci(
    values: list[float],
    *,
    samples: int = 10000,
    confidence: float = 0.95,
    seed: int = 20260710,
    statistic: Callable[[list[float]], float] | None = None,
) -> dict[str, Any]:
    if not values:
        return {
            "count": 0,
            "mean": None,
            "median": None,
            "ci_low": None,
            "ci_high": None,
            "bootstrap_samples": samples,
            "bootstrap_seed": seed,
            "confidence": confidence,
        }
    stat = statistic or (lambda xs: sum(xs) / len(xs))
    rng = random.Random(seed)
    n = len(values)
    draws = [stat([values[rng.randrange(n)] for _ in range(n)]) for _ in range(samples)]
    draws.sort()
    alpha = (1.0 - confidence) / 2.0
    low_idx = max(0, int(alpha * samples))
    high_idx = min(samples - 1, int((1.0 - alpha) * samples))
    return {
        "count": n,
        "mean": sum(values) / n,
        "median": sorted(values)[n // 2],
        "ci_low": draws[low_idx],
        "ci_high": draws[high_idx],
        "bootstrap_samples": samples,
        "bootstrap_seed": seed,
        "confidence": confidence,
    }


def paired_bootstrap_test(
    a: list[float],
    b: list[float],
    *,
    samples: int = 10000,
    seed: int = 20260710,
) -> dict[str, Any]:
    if len(a) != len(b) or len(a) == 0:
        return {
            "comparison_available": False,
            "reason": "paired_case_ids_required",
        }
    diffs = [x - y for x, y in zip(a, b)]
    observed = sum(diffs) / len(diffs)
    rng = random.Random(seed)
    count = 0
    for _ in range(samples):
        sample = [diffs[rng.randrange(len(diffs))] * (1 if rng.random() < 0.5 else -1) for _ in diffs]
        if abs(sum(sample) / len(sample)) >= abs(observed):
            count += 1
    p_value = count / samples
    return {
        "comparison_available": True,
        "mean_difference": observed,
        "p_value_approx": p_value,
        "wins": sum(1 for d in diffs if d > 0),
        "losses": sum(1 for d in diffs if d < 0),
        "ties": sum(1 for d in diffs if d == 0),
        "bootstrap_samples": samples,
        "bootstrap_seed": seed,
    }


def holm_correction(p_values: dict[str, float]) -> dict[str, float]:
    items = sorted(p_values.items(), key=lambda item: item[1])
    m = len(items)
    adjusted: dict[str, float] = {}
    for rank, (name, p) in enumerate(items, start=1):
        adjusted[name] = min(1.0, p * (m - rank + 1))
    return adjusted
