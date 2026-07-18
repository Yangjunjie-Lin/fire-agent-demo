"""Controlled stage timing helpers for the full pipeline."""

from __future__ import annotations

import time
from contextlib import contextmanager
from typing import Any, Callable, Iterator


class StageTimeoutError(TimeoutError):
    """Raised after a cooperative stage deadline is observed."""


@contextmanager
def stage_timer(
    timing: dict[str, Any],
    name: str,
    *,
    cancellation_token: Any = None,
    stage_reporter: Callable[[str, str, dict[str, Any] | None], None] | None = None,
    timeout_seconds: float | None = None,
    report_name: str | None = None,
) -> Iterator[None]:
    """Record wall time for ``name`` into ``timing`` as milliseconds.

    Writes ``timing[name] = <float ms>``. Callers typically pass the
    ``module_latency_ms`` dict so keys align with performance artifacts.
    """
    stage_id = report_name or name
    if cancellation_token is not None:
        cancellation_token.raise_if_cancelled()
    if stage_reporter is not None:
        stage_reporter(stage_id, "running", None)
    started = time.perf_counter()
    try:
        yield
    except Exception as exc:
        if stage_reporter is not None:
            stage_reporter(
                stage_id,
                "failed",
                {"error_type": type(exc).__name__, "error": str(exc)},
            )
        raise
    else:
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)
        if timeout_seconds is not None and elapsed_ms > float(timeout_seconds) * 1000.0:
            reason = (
                f"stage {stage_id} exceeded cooperative timeout "
                f"{float(timeout_seconds):g}s"
            )
            if cancellation_token is not None:
                cancellation_token.cancel(reason)
            if stage_reporter is not None:
                stage_reporter(stage_id, "timeout", {"elapsed_ms": elapsed_ms})
            raise StageTimeoutError(reason)
        if cancellation_token is not None:
            cancellation_token.raise_if_cancelled()
        if stage_reporter is not None:
            stage_reporter(stage_id, "passed", {"elapsed_ms": elapsed_ms})
    finally:
        timing[name] = round((time.perf_counter() - started) * 1000.0, 3)


def merge_execution_trace_latencies(
    module_latency_ms: dict[str, float],
    execution_trace: list[Any],
) -> None:
    """Merge Normative Rule / Knowledge-Evidence / Operational State latencies from ``execution_trace`` into ``module_latency_ms``."""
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
