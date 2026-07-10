"""Agent orchestration layer (Brain, Safety, HITL, Composer, Final Gate).

SAFE-Router Stage 1–5 lives under ``fire_agent_demo.safe_router``.
"""

from .behavior import IncidentInput, QueryDecision, QueryRouter, RiskLevel, Route, run_behavior_demo
from .brain import AgentBrain, run_agent_brain
from .response_composer import ResponseComposer, compose_response
from .safety_checker import SafetyChecker, run_safety_checker
from .human_in_the_loop import HumanInTheLoop, run_human_in_the_loop
from fire_agent_demo.agent.final_response_composer import (
    FinalResponseComposer,
    compose_final_response,
)


def __getattr__(name: str):
    if name in {"SecureOrchestrator", "run_secure_full_pipeline_demo"}:
        from fire_agent_demo.agent.secure_orchestrator import (
            SecureOrchestrator,
            run_secure_full_pipeline_demo,
        )

        values = {
            "SecureOrchestrator": SecureOrchestrator,
            "run_secure_full_pipeline_demo": run_secure_full_pipeline_demo,
        }
        globals().update(values)
        return values[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "IncidentInput",
    "QueryDecision",
    "QueryRouter",
    "RiskLevel",
    "Route",
    "run_behavior_demo",
    "AgentBrain",
    "run_agent_brain",
    "ResponseComposer",
    "compose_response",
    "SafetyChecker",
    "run_safety_checker",
    "HumanInTheLoop",
    "run_human_in_the_loop",
    "FinalResponseComposer",
    "compose_final_response",
    "SecureOrchestrator",
    "run_secure_full_pipeline_demo",
]
