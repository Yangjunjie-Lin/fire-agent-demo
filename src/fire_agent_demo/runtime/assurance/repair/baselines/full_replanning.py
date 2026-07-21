from __future__ import annotations

from ..contracts import MARPProblem
from .common import BaselineResult, action_distance, feasible


class FullReplanning:
    """Construct a future plan without an old-plan preservation preference."""

    name = "Full Replanning"

    def solve(self, problem: MARPProblem) -> BaselineResult:
        prohibited = set(problem.blocked_action_ids) | set(problem.forbidden_action_ids)
        allowed = sorted(
            item.action_id
            for item in problem.candidate_actions
            if item.action_id not in prohibited and item.applicability == "ALLOWED"
        )
        mandatory = [item for item in problem.mandatory_action_ids if item in allowed]
        actions = list(dict.fromkeys(mandatory + allowed))
        plan = {
            "plan_id": problem.scene_id + "_FULL_REPLAN",
            "ordered_action_ids": actions,
            "dependencies": [
                {"action_id": item.action_id, "depends_on": list(item.dependencies)}
                for item in problem.candidate_actions
                if item.action_id in actions
            ],
        }
        is_feasible = feasible(problem, plan)
        return BaselineResult(
            self.name,
            plan if is_feasible else None,
            is_feasible,
            action_distance(problem, plan),
            {"preservation_preference": False},
        )


__all__ = ["FullReplanning"]
