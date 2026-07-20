"""Validate performance.json integrity for resource / freeze experiments."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fire_agent_demo.control_planes.evaluation.common.numeric_helpers import numeric_value

DEFAULT_THROUGHPUT_TOLERANCE = 0.05  # relative


def _skipped(reason: str) -> dict[str, Any]:
    return {
        "performance_integrity_passed": None,
        "status": "skipped",
        "reason": reason,
        "errors": [],
        "checked_path": None,
    }


def _as_float(value: Any) -> float | None:
    return numeric_value(value)


def _module_latency_value(value: Any) -> float | None:
    """Extract a comparable latency from a float or percentile summary dict."""
    if isinstance(value, dict):
        for key in ("max", "mean", "p50", "median"):
            parsed = _as_float(value.get(key))
            if parsed is not None:
                return parsed
        return None
    return _as_float(value)


def validate_performance_integrity(
    performance: dict[str, Any] | None = None,
    *,
    path: Path | None = None,
    throughput_tolerance: float = DEFAULT_THROUGHPUT_TOLERANCE,
    case_metrics: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Check latency/throughput/failure/module/provider consistency.

    Skips with passed=null when performance evidence is absent.
    """
    errors: list[str] = []
    warnings: list[str] = []
    checked_path = str(path).replace("\\", "/") if path is not None else None

    if performance is None:
        if path is None or not path.is_file():
            return _skipped("performance_evidence_absent")
        try:
            performance = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            return {
                "performance_integrity_passed": False,
                "status": "failed",
                "reason": "unreadable_performance",
                "errors": [f"failed to read performance.json: {exc}"],
                "checked_path": checked_path,
            }

    if not isinstance(performance, dict):
        return {
            "performance_integrity_passed": False,
            "status": "failed",
            "reason": "invalid_type",
            "errors": ["performance payload must be a JSON object"],
            "checked_path": checked_path,
        }

    case_count = _as_float(performance.get("case_count"))
    success_count = _as_float(performance.get("success_count"))
    failure_count = _as_float(performance.get("failure_count"))

    if (
        case_count is not None
        and success_count is not None
        and failure_count is not None
    ):
        expected = success_count + failure_count
        if abs(expected - case_count) > 1e-9:
            errors.append(
                f"failure counts inconsistent: "
                f"success({success_count})+failure({failure_count})!={case_count}"
            )
        failure_rate = _as_float(performance.get("failure_rate"))
        if failure_rate is not None and case_count > 0:
            expected_rate = failure_count / case_count
            if abs(expected_rate - failure_rate) > 1e-6:
                errors.append(
                    f"failure_rate inconsistent: recorded={failure_rate} "
                    f"expected={expected_rate}"
                )

    latency = performance.get("latency_ms")
    if isinstance(latency, dict):
        p50 = _as_float(latency.get("p50", latency.get("median")))
        p95 = _as_float(latency.get("p95"))
        p99 = _as_float(latency.get("p99"))
        ordered = [("p50", p50), ("p95", p95), ("p99", p99)]
        present = [(name, value) for name, value in ordered if value is not None]
        for (n1, v1), (n2, v2) in zip(present, present[1:]):
            if v1 > v2 + 1e-9:
                errors.append(f"latency order violated: {n1}={v1} > {n2}={v2}")

        # Successful-case latencies must not be all fixed zeros.
        mean = _as_float(latency.get("mean"))
        median = _as_float(latency.get("median", latency.get("p50")))
        max_lat = _as_float(latency.get("max"))
        success = success_count if success_count is not None else case_count
        if success is not None and success > 0:
            all_zero = (
                (mean is not None and mean == 0.0)
                and (median is not None and median == 0.0)
                and (max_lat is not None and max_lat == 0.0)
            )
            if all_zero:
                errors.append(
                    "successful case latencies are all fixed 0; "
                    "real timing required"
                )
    elif latency is not None:
        errors.append("latency_ms must be an object with percentile fields")

    wall = _as_float(
        performance.get("total_wall_clock_seconds", performance.get("wall_clock_seconds"))
    )
    formal_wall = _as_float(performance.get("formal_wall_clock_seconds"))
    if formal_wall is not None and formal_wall < 0:
        errors.append(f"formal_wall_clock_seconds must be >= 0, got {formal_wall}")

    throughput_payload = performance.get("throughput")
    if isinstance(throughput_payload, dict):
        formal_count = _as_float(performance.get("formal_execution_count"))
        if formal_count is None:
            formal_count = case_count
        checks = [
            (
                "formal_cases_per_second",
                _as_float(throughput_payload.get("formal_cases_per_second")),
                formal_count,
                formal_wall,
            ),
            (
                "successful_formal_cases_per_second",
                _as_float(throughput_payload.get("successful_formal_cases_per_second")),
                success_count,
                formal_wall,
            ),
            (
                "total_run_cases_per_second",
                _as_float(throughput_payload.get("total_run_cases_per_second")),
                success_count,
                wall,
            ),
        ]
        for name, recorded, numerator, denominator in checks:
            if recorded is None:
                continue
            if recorded < 0:
                errors.append(f"throughput.{name} must be >= 0, got {recorded}")
                continue
            if numerator is None or denominator is None:
                continue
            if denominator <= 0:
                if recorded != 0:
                    errors.append(
                        f"throughput.{name} must be 0 when denominator is <= 0"
                    )
                continue
            expected_tp = numerator / denominator
            if expected_tp > 0:
                rel = abs(recorded - expected_tp) / expected_tp
                if rel > throughput_tolerance:
                    errors.append(
                        f"throughput.{name} inconsistent: recorded={recorded} "
                        f"expected≈{expected_tp} "
                        f"(rel_err={rel:.4f} > tol={throughput_tolerance})"
                    )
    elif throughput_payload is not None:
        errors.append("throughput must be an object when present")

    throughput = _as_float(performance.get("throughput_cases_per_second"))
    if throughput_payload is None and throughput is not None:
        denominator = formal_wall if formal_wall is not None else wall
        if success_count is not None and denominator is not None:
            if denominator <= 0:
                errors.append(
                    "wall_clock_seconds must be > 0 when throughput is present"
                )
            else:
                expected_tp = success_count / denominator
                if expected_tp > 0:
                    rel = abs(throughput - expected_tp) / expected_tp
                    if rel > throughput_tolerance:
                        errors.append(
                            f"throughput inconsistent with wall_clock/success_count: "
                            f"recorded={throughput} expected≈{expected_tp} "
                            f"(rel_err={rel:.4f} > tol={throughput_tolerance})"
                        )
    elif throughput is not None and throughput < 0:
        errors.append(f"throughput_cases_per_second must be >= 0, got {throughput}")

    # Module call_count=0 => latency 0; executed modules latency >= 0.
    module_latency = performance.get("module_latency_ms")
    module_calls = performance.get("module_call_counts") or performance.get(
        "module_calls"
    )
    module_lat_values: dict[str, float] = {}
    if isinstance(module_latency, dict):
        for module, lat in module_latency.items():
            lat_v = _module_latency_value(lat)
            if lat_v is None:
                continue
            module_lat_values[str(module)] = lat_v
            if lat_v < 0:
                errors.append(f"module {module} latency_ms < 0: {lat_v}")
            if isinstance(module_calls, dict):
                calls = _as_float(module_calls.get(module))
                if calls is not None and calls == 0 and lat_v != 0:
                    errors.append(
                        f"module {module} call_count=0 but latency_ms={lat_v}"
                    )

        # Executed modules must not all be fixed zeros; skipped must be 0.
        if isinstance(module_calls, dict) and module_calls:
            executed_lats = [
                module_lat_values[m]
                for m, calls in module_calls.items()
                if _as_float(calls) is not None
                and _as_float(calls) > 0
                and m in module_lat_values
            ]
            skipped_nonzero = [
                m
                for m, calls in module_calls.items()
                if _as_float(calls) is not None
                and _as_float(calls) == 0
                and module_lat_values.get(str(m), 0.0) != 0.0
            ]
            if executed_lats and all(v == 0.0 for v in executed_lats):
                errors.append(
                    "executed module latencies are all fixed 0; real timing required"
                )
            for m in skipped_nonzero:
                errors.append(f"skipped module {m} must have latency_ms=0")
        elif module_lat_values:
            # No call counts: still reject all-zero module latency maps.
            if all(v == 0.0 for v in module_lat_values.values()):
                errors.append(
                    "module latencies are all fixed 0; real timing required"
                )

        # end_to_end >= max single-module latency.
        e2e = _as_float(performance.get("end_to_end_latency_ms"))
        if e2e is None and isinstance(latency, dict):
            e2e = _as_float(latency.get("max"))
        if e2e is not None and module_lat_values:
            max_module = max(module_lat_values.values())
            if e2e + 1e-9 < max_module:
                errors.append(
                    f"end_to_end latency ({e2e}) < max module latency ({max_module})"
                )

    # Also accept nested module stats: {module: {latency_ms, call_count}}
    modules = performance.get("modules")
    if isinstance(modules, dict):
        for module, stats in modules.items():
            if not isinstance(stats, dict):
                continue
            calls = _as_float(stats.get("call_count"))
            lat_v = _as_float(stats.get("latency_ms"))
            if lat_v is not None and lat_v < 0:
                errors.append(f"module {module} latency_ms < 0: {lat_v}")
            if calls is not None and calls == 0 and lat_v is not None and lat_v != 0:
                errors.append(
                    f"module {module} call_count=0 but latency_ms={lat_v}"
                )

    reload_count = performance.get("resource_reload_count")
    if reload_count is None:
        cache = performance.get("cache") if isinstance(performance.get("cache"), dict) else {}
        reload_count = cache.get("resource_reload_count")
    if reload_count is not None:
        try:
            if int(reload_count) != 0:
                errors.append(f"resource_reload_count must be 0, got {reload_count}")
        except (TypeError, ValueError):
            errors.append(f"resource_reload_count invalid: {reload_count!r}")

    # Provider call counts consistent if present at multiple levels.
    provider = _as_float(performance.get("provider_llm_calls"))
    mock = _as_float(performance.get("mock_llm_calls"))
    totals = performance.get("llm_call_totals")
    if isinstance(totals, dict):
        tp = _as_float(totals.get("provider_llm_calls"))
        tm = _as_float(totals.get("mock_llm_calls"))
        if provider is not None and tp is not None and provider != tp:
            errors.append(
                f"provider_llm_calls inconsistent: {provider} vs totals={tp}"
            )
        if mock is not None and tm is not None and mock != tm:
            errors.append(f"mock_llm_calls inconsistent: {mock} vs totals={tm}")

    if case_metrics:
        # Cross-check success latencies from case_metrics when available.
        success_lats = []
        for row in case_metrics:
            if row.get("status") in {"failed", "failure", "error"}:
                continue
            latency_value = row.get("latency_ms")
            if latency_value is None:
                latency_value = row.get("end_to_end_latency_ms")
            if latency_value is None:
                metrics = row.get("metrics")
                if isinstance(metrics, dict):
                    latency_value = metrics.get("latency_ms")
            lat = _as_float(latency_value)
            if lat is not None:
                success_lats.append(lat)
        if success_lats and all(v == 0.0 for v in success_lats):
            errors.append(
                "case_metrics successful latencies are all fixed 0; "
                "real timing required"
            )

    return {
        "performance_integrity_passed": not errors,
        "status": "passed" if not errors else "failed",
        "reason": None if not errors else "validation_errors",
        "errors": errors,
        "warnings": warnings,
        "checked_path": checked_path,
        "throughput_tolerance": throughput_tolerance,
    }


def validate_performance_integrity_path(
    path: Path | None,
    *,
    throughput_tolerance: float = DEFAULT_THROUGHPUT_TOLERANCE,
    case_metrics: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if path is None:
        return _skipped("performance_evidence_absent")
    return validate_performance_integrity(
        path=path,
        throughput_tolerance=throughput_tolerance,
        case_metrics=case_metrics,
    )
