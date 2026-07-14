"""Controlled stage timing helpers for the full pipeline."""

from __future__ import annotations

import time
from contextlib import contextmanager
from typing import Any, Iterator


@contextmanager
def stage_timer(timing: dict[str, Any], name: str) -> Iterator[None]:
    """Record wall time for ``name`` into ``timing`` as milliseconds.

    Writes ``timing[name] = <float ms>``. Callers typically pass the
    ``module_latency_ms`` dict so keys align with performance artifacts.
    """
    started = time.perf_counter()
    try:
        yield
    finally:
        timing[name] = round((time.perf_counter() - started) * 1000.0, 3)


def merge_execution_trace_latencies(
    module_latency_ms: dict[str, float],
    execution_trace: list[Any],
) -> None:
    """Merge 4A/4B/4C latencies from ``execution_trace`` into ``module_latency_ms``."""
    for entry in execution_trace:
        if not isinstance(entry, dict):
            continue
        module_id = entry.get("module_id")
        if not module_id:
            continue
        module_latency_ms[str(module_id)] = float(entry.get("latency_ms") or 0.0)


def mark_skipped(module_latency_ms: dict[str, float], *names: str) -> None:
    """Record skipped/ablated modules as 0.0 ms (idempotent overwrite)."""
    for name in names:
        module_latency_ms[name] = 0.0
