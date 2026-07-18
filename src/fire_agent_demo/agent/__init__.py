"""Deprecated aggregate façade for pre-consolidation agent imports."""

from fire_agent_demo.compatibility import warn_deprecated_import
from fire_agent_demo.runtime.stages.decision.agent_brain import (
    AgentBrain,
    AgentBrainRouter,
    run_agent_brain,
    run_agent_brain_with_mode,
)
from fire_agent_demo.runtime.stages.input.incident_shell import (
    IncidentInput,
    QueryDecision,
    QueryRouter,
    RiskLevel,
    Route,
)
from fire_agent_demo.runtime.stages.safety.hitl import (
    HumanInTheLoop,
    run_human_in_the_loop,
)
from .safety_checker import SafetyChecker, run_safety_checker

warn_deprecated_import(
    "fire_agent_demo.agent",
    "fire_agent_demo.runtime.stages.decision.agent_brain",
)

__all__ = [
    "AgentBrain",
    "AgentBrainRouter",
    "HumanInTheLoop",
    "IncidentInput",
    "QueryDecision",
    "QueryRouter",
    "RiskLevel",
    "Route",
    "SafetyChecker",
    "run_agent_brain",
    "run_agent_brain_with_mode",
    "run_human_in_the_loop",
    "run_safety_checker",
]
