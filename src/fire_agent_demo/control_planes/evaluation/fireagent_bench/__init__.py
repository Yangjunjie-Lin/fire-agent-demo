"""FireAgent-Bench v1: unified offline evaluation for fire-emergency agents.

Imports are lazy so production modules can depend on the declarative benchmark
taxonomy without importing the runner or creating a SAFE-Router cycle.
"""

from __future__ import annotations

from typing import Any


__all__ = [
    "SUPPORTED_METHODS",
    "evaluate_benchmark",
    "export_fireagent_prediction_trace",
    "run_benchmark",
    "run_methods",
    "validate_case",
    "validate_prediction",
]


def __getattr__(name: str) -> Any:
    if name in {"SUPPORTED_METHODS", "run_benchmark", "run_methods"}:
        from fire_agent_demo.control_planes.evaluation.fireagent_bench.execution.runner import (
            SUPPORTED_METHODS,
            run_benchmark,
            run_methods,
        )

        return {
            "SUPPORTED_METHODS": SUPPORTED_METHODS,
            "run_benchmark": run_benchmark,
            "run_methods": run_methods,
        }[name]
    if name == "evaluate_benchmark":
        from fire_agent_demo.control_planes.evaluation.fireagent_bench.scoring.evaluator import (
            evaluate_benchmark,
        )

        return evaluate_benchmark
    if name == "export_fireagent_prediction_trace":
        from fire_agent_demo.control_planes.evaluation.fireagent_bench.execution.prediction_export import (
            export_fireagent_prediction_trace,
        )

        return export_fireagent_prediction_trace
    if name in {"validate_case", "validate_prediction"}:
        from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.schema import (
            validate_case,
            validate_prediction,
        )

        return {
            "validate_case": validate_case,
            "validate_prediction": validate_prediction,
        }[name]
    raise AttributeError(name)
