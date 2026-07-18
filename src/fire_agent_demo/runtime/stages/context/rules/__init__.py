"""Atomic Rule-CAG 2.0 compatibility and deterministic reasoning."""

from fire_agent_demo.runtime.stages.context.rules.atomic import adapt_legacy_rule, validate_atomic_rule
from fire_agent_demo.runtime.stages.context.rules.applicability import evaluate_rule_applicability
from fire_agent_demo.runtime.stages.context.rules.conflicts import resolve_rule_conflict

__all__ = [
    "adapt_legacy_rule",
    "evaluate_rule_applicability",
    "resolve_rule_conflict",
    "validate_atomic_rule",
]
