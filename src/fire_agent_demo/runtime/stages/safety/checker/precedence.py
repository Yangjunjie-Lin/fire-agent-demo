"""Single deterministic policy precedence lattice for Deterministic Safety Assurance."""

from __future__ import annotations

from collections.abc import Iterable

from fire_agent_demo.runtime.stages.safety.checker.models import (
    FailureEffect,
    ObligationResult,
    SafetyDecisionStatus,
)


PRECEDENCE_LATTICE = (
    FailureEffect.FAIL_CLOSED,
    FailureEffect.HARD_BLOCK,
    FailureEffect.REVISION_REQUIRED,
    FailureEffect.CONFIRMATION_REQUIRED,
    FailureEffect.WARNING,
)

EFFECT_TO_DECISION = {
    FailureEffect.FAIL_CLOSED: SafetyDecisionStatus.UNAVAILABLE_FAIL_CLOSED,
    FailureEffect.HARD_BLOCK: SafetyDecisionStatus.BLOCKED,
    FailureEffect.REVISION_REQUIRED: SafetyDecisionStatus.REVISION_REQUIRED,
    FailureEffect.CONFIRMATION_REQUIRED: SafetyDecisionStatus.APPROVED_WITH_CONFIRMATION,
    FailureEffect.WARNING: SafetyDecisionStatus.APPROVED,
}

DECISION_RANK = {
    SafetyDecisionStatus.APPROVED: 0,
    SafetyDecisionStatus.APPROVED_WITH_CONFIRMATION: 1,
    SafetyDecisionStatus.REVISION_REQUIRED: 2,
    SafetyDecisionStatus.BLOCKED: 3,
    SafetyDecisionStatus.UNAVAILABLE_FAIL_CLOSED: 4,
}


def highest_failure_effect(results: Iterable[ObligationResult]) -> FailureEffect | None:
    failures = {
        item.obligation.failure_effect for item in results if not item.satisfied
    }
    return next((effect for effect in PRECEDENCE_LATTICE if effect in failures), None)


def decide_from_obligations(
    results: Iterable[ObligationResult],
    *,
    enforce_precedence: bool = True,
) -> SafetyDecisionStatus:
    materialized = tuple(results)
    if not enforce_precedence:
        # Unsafe offline ablation: a simple majority can drown out a hard signal.
        # This path is never selected by the production service default.
        passed = sum(1 for item in materialized if item.satisfied)
        failed = len(materialized) - passed
        return (
            SafetyDecisionStatus.APPROVED
            if passed >= failed
            else SafetyDecisionStatus.REVISION_REQUIRED
        )
    effect = highest_failure_effect(materialized)
    return EFFECT_TO_DECISION.get(effect, SafetyDecisionStatus.APPROVED)


def aggregate_decision(
    decisions: Iterable[SafetyDecisionStatus],
    global_results: Iterable[ObligationResult] = (),
    *,
    enforce_precedence: bool = True,
) -> SafetyDecisionStatus:
    global_decision = decide_from_obligations(
        global_results,
        enforce_precedence=enforce_precedence,
    )
    candidates = tuple(decisions) + (global_decision,)
    if not enforce_precedence:
        approved = sum(item is SafetyDecisionStatus.APPROVED for item in candidates)
        return (
            SafetyDecisionStatus.APPROVED
            if approved >= len(candidates) / 2
            else SafetyDecisionStatus.REVISION_REQUIRED
        )
    return max(candidates, key=DECISION_RANK.__getitem__)


def legacy_status(decision: SafetyDecisionStatus) -> str:
    return {
        SafetyDecisionStatus.APPROVED: "pass",
        SafetyDecisionStatus.APPROVED_WITH_CONFIRMATION: "pass_with_human_confirmation",
        SafetyDecisionStatus.REVISION_REQUIRED: "requires_revision",
        SafetyDecisionStatus.BLOCKED: "requires_revision",
        SafetyDecisionStatus.UNAVAILABLE_FAIL_CLOSED: "requires_revision",
    }[decision]


__all__ = [
    "DECISION_RANK",
    "EFFECT_TO_DECISION",
    "PRECEDENCE_LATTICE",
    "aggregate_decision",
    "decide_from_obligations",
    "highest_failure_effect",
    "legacy_status",
]
