"""Holm multiple-comparison correction primitive."""
from __future__ import annotations

from typing import Sequence


def holm_corrected_pvalues(pvalues: Sequence[float]) -> list[float]:
    indexed = sorted(enumerate(float(p) for p in pvalues), key=lambda item: item[1])
    m = len(indexed)
    corrected = [0.0] * m
    running = 0.0
    for rank, (idx, pval) in enumerate(indexed, start=1):
        adj = min(1.0, pval * (m - rank + 1))
        running = max(running, adj)
        corrected[idx] = running
    return corrected


__all__ = ["holm_corrected_pvalues"]
