"""Stable JSON-ready gold evaluation reporting."""

from __future__ import annotations

from typing import Any

from .evaluator import GoldEvaluationResult


def evaluation_report(result: GoldEvaluationResult) -> dict[str, Any]:
    return {
        "domain": result.domain,
        "case_count": result.case_count,
        "metrics": result.metrics.to_dict(),
        "failed_cases": list(result.failed_cases),
        "case_metrics": result.case_metrics,
    }


__all__ = ["evaluation_report"]
