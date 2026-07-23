"""Leakage-separated oracle and baseline comparison utilities."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .baselines import (
    ClassicalActionDistanceRepair,
    FullPipelineRerun,
    FullReplanning,
    GreedyLocalReplacement,
)
from .baselines.common import action_distance
from .contracts import MARPProblem
from .exact_solver import MARPExactSolver
from .metrics import optimality_gap
from .objective import evaluate_plan_cost
from .scalable_solver import MARPScalableSolver


@dataclass(frozen=True, slots=True)
class MethodComparison:
    method: str
    feasible: bool
    marp_cost: int | None
    action_edit_distance: int | None
    preserved_steps: int
    latency_ms: float | None
    optimality_gap: float | None
    metadata: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "feasible": self.feasible,
            "marp_cost": self.marp_cost,
            "action_edit_distance": self.action_edit_distance,
            "preserved_steps": self.preserved_steps,
            "latency_ms": self.latency_ms,
            "optimality_gap": self.optimality_gap,
            "metadata": self.metadata,
        }


def compare_methods(problem: MARPProblem) -> tuple[MethodComparison, ...]:
    exact_result = MARPExactSolver().solve(problem)
    scalable_result = MARPScalableSolver().solve(problem)
    oracle_cost = (
        exact_result.solution.objective_value
        if exact_result.solution.status == "OPTIMAL"
        else None
    )
    rows: list[MethodComparison] = []

    def preserved_steps(candidate_plan: dict[str, Any] | None) -> int:
        ordered = list((candidate_plan or {}).get("ordered_action_ids", ()))
        return sum(
            index < len(ordered) and ordered[index] == str(step.get("action_id"))
            for index, step in enumerate(problem.original_steps)
        )

    for baseline in (
        ClassicalActionDistanceRepair(),
        FullReplanning(),
        FullPipelineRerun(),
        GreedyLocalReplacement(),
    ):
        result = baseline.solve(problem)
        cost = (
            evaluate_plan_cost(problem, result.candidate_plan).total_cost
            if result.candidate_plan
            else None
        )
        rows.append(
            MethodComparison(
                result.method,
                result.feasible,
                cost,
                result.action_edit_distance if result.candidate_plan else None,
                preserved_steps(result.candidate_plan),
                None,
                optimality_gap(cost, oracle_cost),
                result.metadata,
            )
        )
    for name, result, latency in (
        ("Exact MARP", exact_result.solution, exact_result.solver_time_ms),
        ("Scalable MARP", scalable_result.solution, scalable_result.latency_ms),
    ):
        rows.append(
            MethodComparison(
                name,
                bool(result.candidate_plan and result.hard_constraints_satisfied),
                result.objective_value,
                action_distance(problem, result.candidate_plan)
                if result.candidate_plan
                else None,
                preserved_steps(result.candidate_plan),
                latency,
                optimality_gap(result.objective_value, oracle_cost),
                {"status": result.status, "fallback_used": result.fallback_used},
            )
        )
    return tuple(rows)


__all__ = ["MethodComparison", "compare_methods"]
