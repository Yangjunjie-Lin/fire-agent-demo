"""Compatibility facade for the modular deterministic Deterministic Safety Assurance."""

from fire_agent_demo.compatibility import warn_deprecated_import
from fire_agent_demo.runtime.stages.safety.checker.service import (
    SafetyChecker,
    run_safety_checker,
)

warn_deprecated_import(
    "fire_agent_demo.agent.safety_checker",
    "fire_agent_demo.runtime.stages.safety.checker",
)

__all__ = ["SafetyChecker", "run_safety_checker"]
