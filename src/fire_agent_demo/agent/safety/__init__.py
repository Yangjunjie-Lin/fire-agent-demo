"""Deprecated Safety Checker package import path."""

from fire_agent_demo.compatibility import warn_deprecated_import
from fire_agent_demo.runtime.stages.safety.checker import (
    ActionSafetyDecision,
    ConflictStatus,
    FailureEffect,
    FreshnessStatus,
    SafetyDecisionStatus,
    SafetyObligation,
    SupportStatus,
    run_safety_checker,
)

warn_deprecated_import(
    "fire_agent_demo.agent.safety",
    "fire_agent_demo.runtime.stages.safety.checker",
)

__all__ = [
    "ActionSafetyDecision",
    "ConflictStatus",
    "FailureEffect",
    "FreshnessStatus",
    "SafetyDecisionStatus",
    "SafetyObligation",
    "SupportStatus",
    "run_safety_checker",
]
