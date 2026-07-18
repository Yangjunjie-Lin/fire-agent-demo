"""Null-aware numeric helpers for benchmark reporting and interop fairness."""

from __future__ import annotations

from typing import Any


def first_not_none(*values: Any) -> Any:
    """Return the first value that is not None (0.0 and 0 are valid)."""
    for value in values:
        if value is not None:
            return value
    return None


def numeric_value(value: Any, default: float | None = None) -> float | None:
    """Coerce int/float; never treat 0.0 as missing."""
    if isinstance(value, (int, float)):
        return float(value)
    return default


def format_metric(value: Any, *, digits: int = 4) -> str:
    numeric = numeric_value(value)
    if numeric is None:
        return "N/A"
    return f"{numeric:.{digits}f}"
