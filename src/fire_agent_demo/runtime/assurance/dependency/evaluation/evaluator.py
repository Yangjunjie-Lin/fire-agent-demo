"""Compile gold cases and evaluate only against human-authored labels."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..compiler import DependencyCompilationResult, DependencyCompiler
from ..config import DependencyCompilerConfig
from ..contracts import DependencyCandidate, DependencyExpectation
from ..metrics import DependencyEvaluationMetrics, evaluate_dependencies
from .gold_cases import DependencyGoldCase, GOLD_TIME


@dataclass(frozen=True, slots=True)
class GoldEvaluationResult:
    domain: str
    case_count: int
    metrics: DependencyEvaluationMetrics
    case_metrics: dict[str, dict[str, Any]]
    failed_cases: tuple[str, ...]
    compilations: tuple[DependencyCompilationResult, ...]


def evaluate_gold_cases(
    cases: tuple[DependencyGoldCase, ...],
    *,
    config: DependencyCompilerConfig | None = None,
) -> GoldEvaluationResult:
    compilations = []
    all_expected: list[DependencyExpectation] = []
    all_candidates: list[DependencyCandidate] = []
    case_metrics: dict[str, dict[str, Any]] = {}
    failed = []
    for case in cases:
        result = DependencyCompiler(clock=lambda: GOLD_TIME).compile(
            plan_version=case.plan_version,
            normalized_runtime_result=case.normalized_result,
            state_snapshot=case.state_snapshot,
            source_bundle=case.source_bundle,
            config=config,
        )
        metrics = evaluate_dependencies(case.expected_dependencies, result.candidates)
        case_metrics[case.case_id] = metrics.to_dict()
        if metrics.false_positive_keys or metrics.false_negative_keys:
            failed.append(case.case_id)
        compilations.append(result)
        all_expected.extend(case.expected_dependencies)
        all_candidates.extend(result.candidates)
    aggregate = evaluate_dependencies(tuple(all_expected), tuple(all_candidates))
    return GoldEvaluationResult(
        domain=cases[0].domain if cases else "EMPTY",
        case_count=len(cases),
        metrics=aggregate,
        case_metrics=case_metrics,
        failed_cases=tuple(sorted(failed)),
        compilations=tuple(compilations),
    )


__all__ = ["GoldEvaluationResult", "evaluate_gold_cases"]
