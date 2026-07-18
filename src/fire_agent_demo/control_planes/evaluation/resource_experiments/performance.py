"""Latency percentiles, throughput, and warmup exclusion."""

from __future__ import annotations

import math
from typing import Any, Iterable, Sequence


def percentile(values: Sequence[float], p: float) -> float:
    """Linear-interpolation percentile; empty -> 0.0."""
    if not values:
        return 0.0
    if p <= 0:
        return float(min(values))
    if p >= 100:
        return float(max(values))
    xs = sorted(float(v) for v in values)
    if len(xs) == 1:
        return xs[0]
    rank = (len(xs) - 1) * (p / 100.0)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return xs[low]
    weight = rank - low
    return xs[low] * (1.0 - weight) + xs[high] * weight


def latency_summary(values: Sequence[float], *, small_sample_threshold: int = 20) -> dict[str, Any]:
    xs = [float(v) for v in values]
    n = len(xs)
    if n == 0:
        return {
            "mean": 0.0,
            "median": 0.0,
            "p50": 0.0,
            "p95": 0.0,
            "p99": 0.0,
            "min": 0.0,
            "max": 0.0,
            "count": 0,
            "small_sample": True,
        }
    mean = sum(xs) / n
    p50 = percentile(xs, 50)
    p95 = percentile(xs, 95)
    p99 = percentile(xs, 99)
    return {
        "mean": round(mean, 3),
        "median": round(p50, 3),
        "p50": round(p50, 3),
        "p95": round(p95, 3),
        "p99": round(p99, 3),
        "min": round(min(xs), 3),
        "max": round(max(xs), 3),
        "count": n,
        "small_sample": n < small_sample_threshold,
    }


def module_latency_summary(
    per_case_modules: Iterable[dict[str, float]],
    *,
    small_sample_threshold: int = 20,
) -> dict[str, dict[str, Any]]:
    buckets: dict[str, list[float]] = {}
    for row in per_case_modules:
        for key, value in row.items():
            buckets.setdefault(str(key), []).append(float(value))
    return {
        key: latency_summary(vals, small_sample_threshold=small_sample_threshold)
        for key, vals in sorted(buckets.items())
    }


def _round_optional_ms(value: float | None) -> float | None:
    if value is None:
        return None
    return round(float(value), 3)


def build_performance_summary(
    *,
    case_count: int,
    success_count: int,
    failure_count: int,
    wall_clock_seconds: float,
    formal_latencies_ms: Sequence[float],
    warmup_latencies_ms: Sequence[float],
    module_latencies: Iterable[dict[str, float]] | None = None,
    provider_llm_calls: int = 0,
    mock_llm_calls: int = 0,
    resource_reload_count: int = 0,
    warmup_wall_clock_seconds: float = 0.0,
    formal_execution_count: int | None = None,
    unique_case_count: int | None = None,
    repetitions: int = 1,
    formal_wall_clock_seconds: float | None = None,
    total_wall_clock_seconds: float | None = None,
    resource_load_latency_ms: float | None = None,
    runtime_config_load_latency_ms: float | None = None,
    dataset_load_latency_ms: float | None = None,
    formal_gate_latency_ms: float | None = None,
    artifact_write_latency_ms: float | None = None,
) -> dict[str, Any]:
    formal_n = int(
        formal_execution_count if formal_execution_count is not None else case_count
    )
    unique_n = int(unique_case_count if unique_case_count is not None else case_count)
    failure_rate = (failure_count / formal_n) if formal_n else 0.0
    total_wall = float(
        total_wall_clock_seconds
        if total_wall_clock_seconds is not None
        else wall_clock_seconds
    )
    warmup_wall = float(warmup_wall_clock_seconds)
    formal_wall = float(
        formal_wall_clock_seconds
        if formal_wall_clock_seconds is not None
        else max(total_wall - warmup_wall, 0.0)
    )
    formal_cases_per_second = (formal_n / formal_wall) if formal_wall > 0 else 0.0
    successful_formal_cases_per_second = (
        (success_count / formal_wall) if formal_wall > 0 else 0.0
    )
    total_run_cases_per_second = (success_count / total_wall) if total_wall > 0 else 0.0
    formal = latency_summary(formal_latencies_ms)
    warmup = latency_summary(warmup_latencies_ms)
    return {
        "case_count": case_count,
        "formal_execution_count": formal_n,
        "unique_case_count": unique_n,
        "repetitions": int(repetitions),
        "success_count": success_count,
        "failure_count": failure_count,
        "failure_rate": round(failure_rate, 6),
        "wall_clock_seconds": round(total_wall, 6),
        "total_wall_clock_seconds": round(total_wall, 6),
        "formal_wall_clock_seconds": round(formal_wall, 6),
        "throughput": {
            "formal_cases_per_second": round(formal_cases_per_second, 6),
            "successful_formal_cases_per_second": round(
                successful_formal_cases_per_second,
                6,
            ),
            "total_run_cases_per_second": round(total_run_cases_per_second, 6),
        },
        # Compatibility alias: successful formal cases / formal wall time.
        "throughput_cases_per_second": round(successful_formal_cases_per_second, 6),
        "latency_ms": formal,
        "warmup_latency_ms": warmup,
        "warmup_wall_clock_seconds": round(warmup_wall, 6),
        "resource_load_latency_ms": _round_optional_ms(resource_load_latency_ms),
        "runtime_config_load_latency_ms": _round_optional_ms(
            runtime_config_load_latency_ms
        ),
        "dataset_load_latency_ms": _round_optional_ms(dataset_load_latency_ms),
        "formal_gate_latency_ms": _round_optional_ms(formal_gate_latency_ms),
        "artifact_write_latency_ms": _round_optional_ms(artifact_write_latency_ms),
        "module_latency_ms": module_latency_summary(module_latencies or []),
        "provider_llm_calls": int(provider_llm_calls),
        "mock_llm_calls": int(mock_llm_calls),
        "resource_reload_count": int(resource_reload_count),
        "estimated_cost": None,
        "small_sample": bool(formal.get("small_sample")),
    }
