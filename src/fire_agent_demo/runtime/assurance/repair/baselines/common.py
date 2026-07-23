from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..constraints import MARPConstraintCompiler
from ..contracts import MARPProblem


@dataclass(frozen=True, slots=True)
class BaselineResult:
    method: str
    candidate_plan: dict[str, Any] | None
    feasible: bool
    action_edit_distance: int
    metadata: dict[str, Any]


def action_distance(problem: MARPProblem, plan: dict[str, Any] | None) -> int:
    original = [str(item.get("action_id")) for item in problem.original_steps]
    candidate = [str(item) for item in (plan or {}).get("ordered_action_ids", ())]
    overlap = sum(left == right for left, right in zip(original, candidate))
    return max(len(original), len(candidate)) - overlap


def feasible(problem: MARPProblem, plan: dict[str, Any]) -> bool:
    return MARPConstraintCompiler().check(problem, plan).hard_constraints_satisfied


__all__ = ["BaselineResult", "action_distance", "feasible"]
