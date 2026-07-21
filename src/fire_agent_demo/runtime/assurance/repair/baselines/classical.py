from __future__ import annotations

from itertools import product

from ..contracts import MARPProblem
from .common import BaselineResult, action_distance, feasible


class ClassicalActionDistanceRepair:
    """Minimize action edits only; assurance costs are deliberately absent."""

    name = "Classical Plan Repair"

    def solve(self, problem: MARPProblem) -> BaselineResult:
        original = [str(item.get("action_id")) for item in problem.original_steps]
        mutable = [
            index
            for index, step in enumerate(problem.original_steps)
            if str(step.get("step_id")) in problem.mutable_step_ids
        ]
        allowed = [
            item.action_id
            for item in problem.candidate_actions
            if item.action_id
            not in set(problem.blocked_action_ids) | set(problem.forbidden_action_ids)
        ]
        best = None
        for replacements in product(allowed, repeat=len(mutable)):
            actions = list(original)
            for index, value in zip(mutable, replacements):
                actions[index] = value
            if len(actions) != len(set(actions)):
                continue
            plan = {
                "plan_id": problem.scene_id + "_CLASSICAL",
                "ordered_action_ids": actions,
                "dependencies": list(problem.ordering_constraints),
            }
            if feasible(problem, plan):
                key = (action_distance(problem, plan), tuple(actions))
                if best is None or key < best[0]:
                    best = (key, plan)
        return BaselineResult(
            self.name,
            best[1] if best else None,
            best is not None,
            best[0][0] if best else len(original),
            {"objective": "action_edit_distance_only"},
        )


__all__ = ["ClassicalActionDistanceRepair"]
