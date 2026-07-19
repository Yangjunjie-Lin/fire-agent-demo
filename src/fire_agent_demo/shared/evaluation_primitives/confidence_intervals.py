"""Bootstrap confidence-interval primitives without plane metrics."""
from __future__ import annotations

import math
import random
from typing import Sequence


def bootstrap_mean_ci(
    values: Sequence[float],
    *,
    iterations: int = 1000,
    alpha: float = 0.05,
    seed: int = 0,
) -> tuple[float | None, float | None, float | None]:
    sample = [float(v) for v in values]
    if not sample:
        return None, None, None
    mean = sum(sample) / len(sample)
    if len(sample) == 1 or iterations < 1:
        return mean, mean, mean
    rng = random.Random(seed)
    means: list[float] = []
    n = len(sample)
    for _ in range(iterations):
        draw = [sample[rng.randrange(n)] for _ in range(n)]
        means.append(sum(draw) / n)
    means.sort()
    lo_idx = max(0, int(math.floor((alpha / 2) * iterations)))
    hi_idx = min(iterations - 1, int(math.ceil((1 - alpha / 2) * iterations)) - 1)
    return mean, means[lo_idx], means[hi_idx]


__all__ = ["bootstrap_mean_ci"]
