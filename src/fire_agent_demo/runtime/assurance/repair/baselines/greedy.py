from __future__ import annotations

from ..contracts import MARPProblem
from .common import BaselineResult, action_distance, feasible


class GreedyLocalReplacement:
    name = "Greedy Local Replacement"

    def solve(self, problem: MARPProblem) -> BaselineResult:
        original = [str(item.get("action_id")) for item in problem.original_steps]
        mutable = [
            index
            for index, step in enumerate(problem.original_steps)
            if str(step.get("step_id")) in problem.mutable_step_ids
        ]
        prohibited = set(problem.blocked_action_ids) | set(problem.forbidden_action_ids)
        for position in mutable:
            for action in sorted(
                problem.candidate_actions, key=lambda item: item.action_id
            ):
                if (
                    action.action_id in prohibited
                    or action.applicability != "ALLOWED"
                    or action.action_id in original
                ):
                    continue
                actions = list(original)
                actions[position] = action.action_id
                plan = {
                    "plan_id": problem.scene_id + "_GREEDY",
                    "ordered_action_ids": actions,
                    "dependencies": list(problem.ordering_constraints),
                }
                if feasible(problem, plan):
                    return BaselineResult(
                        self.name,
                        plan,
                        True,
                        action_distance(problem, plan),
                        {"selection": "first_feasible_canonical"},
                    )
        return BaselineResult(
            self.name, None, False, len(original), {"selection": "none"}
        )


__all__ = ["GreedyLocalReplacement"]
