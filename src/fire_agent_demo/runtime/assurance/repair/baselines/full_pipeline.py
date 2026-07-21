from __future__ import annotations

from typing import Any, Callable

from ..contracts import MARPProblem
from .common import BaselineResult


class FullPipelineRerun:
    name = "Full Pipeline Re-run"

    def __init__(
        self, runner: Callable[[dict[str, Any]], dict[str, Any]] | None = None
    ):
        self.runner = runner

    def solve(self, problem: MARPProblem) -> BaselineResult:
        if self.runner is None:
            return BaselineResult(
                self.name,
                None,
                False,
                0,
                {"status": "runner_unavailable", "release_authority": False},
            )
        try:
            payload = self.runner({"marp_problem": problem.to_dict()})
        except Exception as exc:
            return BaselineResult(
                self.name,
                None,
                False,
                0,
                {
                    "status": "failed",
                    "error": type(exc).__name__,
                    "release_authority": False,
                },
            )
        return BaselineResult(
            self.name,
            None,
            False,
            0,
            {
                "status": "completed",
                "output": payload,
                "counted_as_marp_success": False,
                "release_authority": False,
            },
        )


__all__ = ["FullPipelineRerun"]
