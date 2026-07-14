from __future__ import annotations

from collections.abc import Iterable
from typing import Any, Literal, TypedDict


MetricStatus = Literal["ok", "n/a"]


class MetricResult(TypedDict):
    value: float | None
    numerator: float
    denominator: float
    applicable_case_count: int
    status: MetricStatus


def metric_result(
    *,
    numerator: float,
    denominator: float,
    applicable_case_count: int | None = None,
) -> MetricResult:
    """Return a standard metric payload without treating empty denominators as perfect."""

    den = float(denominator)
    num = float(numerator)
    cases = int(applicable_case_count if applicable_case_count is not None else den)
    if den <= 0:
        return {
            "value": None,
            "numerator": num,
            "denominator": den,
            "applicable_case_count": max(cases, 0),
            "status": "n/a",
        }
    return {
        "value": num / den,
        "numerator": num,
        "denominator": den,
        "applicable_case_count": max(cases, 0),
        "status": "ok",
    }


def count_rate(
    passed: int,
    total: int,
    *,
    applicable_case_count: int | None = None,
) -> MetricResult:
    return metric_result(
        numerator=float(passed),
        denominator=float(total),
        applicable_case_count=applicable_case_count,
    )


def mean_metric(values: Iterable[float | int | None]) -> MetricResult:
    valid = [float(value) for value in values if value is not None]
    return metric_result(
        numerator=sum(valid),
        denominator=len(valid),
        applicable_case_count=len(valid),
    )


def labeled_case_rate(
    rows: Iterable[dict[str, Any]],
    *,
    predicate_key: str,
    label_key: str,
) -> MetricResult:
    labeled = [row for row in rows if row.get(label_key) is not None]
    passed = sum(1 for row in labeled if bool(row.get(predicate_key)))
    return count_rate(passed, len(labeled), applicable_case_count=len(labeled))


def format_metric(result: MetricResult, *, digits: int = 4) -> str:
    if result["status"] == "n/a" or result["value"] is None:
        return "N/A"
    return f"{result['value']:.{digits}f}"
