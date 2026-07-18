"""Compatibility facade for the modular deterministic Safety Checker M2."""

from fire_agent_demo.agent.safety.service import (
    SafetyChecker,
    run_safety_checker,
)

__all__ = ["SafetyChecker", "run_safety_checker"]
