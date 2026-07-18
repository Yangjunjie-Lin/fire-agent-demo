"""Deterministic Risk × Confidence obligation evaluation for Deterministic Safety Assurance."""

from __future__ import annotations

import math
from typing import Any

from fire_agent_demo.runtime.stages.safety.checker.models import (
    FailureEffect,
    ObligationResult,
    ObligationType,
    RepairType,
    SafetyObligation,
    ValidatedSafetyInput,
)


POLICY_ID = "POLICY_RISK_CONFIDENCE_M2"
OBLIGATION_ID = "OBL_RISK_CONFIDENCE_GLOBAL"
CONFIRMATION_ID = "CONFIRM_HIGH_RISK_CONFIDENCE"
HIGH_RISK_LEVELS = frozenset({"high", "critical"})
KNOWN_RISK_LEVELS = frozenset({"low", "medium", "high", "critical"})


def _obligation(effect: FailureEffect) -> SafetyObligation:
    return SafetyObligation(
        obligation_id=OBLIGATION_ID,
        obligation_type=ObligationType.RISK_CONFIDENCE,
        scope="global",
        severity="critical",
        policy_id=POLICY_ID,
        evidence_requirement=(
            "canonical risk_assessment with bounded confidence_score for high or "
            "critical risk"
        ),
        confirmation_requirement=(
            "operator confirmation when high-risk confidence is below the HITL "
            "escalation threshold but not evidence-insufficient"
        ),
        failure_effect=effect,
    )


def _result(
    *,
    satisfied: bool,
    effect: FailureEffect,
    reason_code: str,
    detail: str,
    confirmation_ids: tuple[str, ...] = (),
    repair_type: RepairType | None = None,
) -> ObligationResult:
    return ObligationResult(
        obligation=_obligation(effect),
        satisfied=satisfied,
        reason_code=reason_code,
        detail=detail,
        confirmation_ids=confirmation_ids,
        repair_type=repair_type,
    )


def _bounded_number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    score = float(value)
    if not math.isfinite(score) or not 0.0 <= score <= 1.0:
        return None
    return score


def evaluate_risk_confidence(
    validated: ValidatedSafetyInput,
    *,
    evidence_insufficiency_threshold: float,
    hitl_escalation_threshold: float,
) -> list[ObligationResult]:
    """Evaluate one global obligation without trusting upstream HITL flags."""

    evidence_threshold = _bounded_number(evidence_insufficiency_threshold)
    hitl_threshold = _bounded_number(hitl_escalation_threshold)
    if (
        evidence_threshold is None
        or hitl_threshold is None
        or evidence_threshold > hitl_threshold
    ):
        return [
            _result(
                satisfied=False,
                effect=FailureEffect.FAIL_CLOSED,
                reason_code="invalid_risk_confidence_thresholds",
                detail=(
                    "Risk × Confidence thresholds must satisfy "
                    "0 <= evidence_insufficiency_threshold <= "
                    "hitl_escalation_threshold <= 1."
                ),
            )
        ]

    risk = validated.risk_assessment
    if not risk:
        return [
            _result(
                satisfied=False,
                effect=FailureEffect.FAIL_CLOSED,
                reason_code="missing_risk_assessment",
                detail="Canonical ESCP handoff omitted risk_assessment.",
            )
        ]

    risk_level = str(risk.get("risk_level") or "").strip().lower()
    if risk_level not in KNOWN_RISK_LEVELS:
        return [
            _result(
                satisfied=False,
                effect=FailureEffect.FAIL_CLOSED,
                reason_code="invalid_risk_level",
                detail="risk_assessment.risk_level is missing or non-canonical.",
            )
        ]

    if risk_level not in HIGH_RISK_LEVELS:
        return [
            _result(
                satisfied=True,
                effect=FailureEffect.FAIL_CLOSED,
                reason_code="risk_confidence_not_high_risk",
                detail=f"risk_level={risk_level}",
            )
        ]

    confidence = _bounded_number(risk.get("confidence_score"))
    if confidence is None:
        missing = "confidence_score" not in risk or risk.get("confidence_score") is None
        return [
            _result(
                satisfied=False,
                effect=FailureEffect.FAIL_CLOSED,
                reason_code=(
                    "critical_risk_confidence_unknown"
                    if missing
                    else "invalid_confidence_score"
                ),
                detail=(
                    "High or critical risk requires a finite numeric confidence_score "
                    "within [0,1]."
                ),
            )
        ]

    if confidence < evidence_threshold:
        return [
            _result(
                satisfied=False,
                effect=FailureEffect.REVISION_REQUIRED,
                reason_code="high_risk_confidence_insufficient",
                detail=(
                    f"confidence_score={confidence} is below "
                    f"evidence_insufficiency_threshold={evidence_threshold}."
                ),
                repair_type=RepairType.RETRIEVE_EVIDENCE,
            )
        ]

    if confidence < hitl_threshold:
        return [
            _result(
                satisfied=False,
                effect=FailureEffect.CONFIRMATION_REQUIRED,
                reason_code="high_risk_requires_confirmation",
                detail=(
                    f"confidence_score={confidence} is below "
                    f"hitl_escalation_threshold={hitl_threshold}."
                ),
                confirmation_ids=(CONFIRMATION_ID,),
                repair_type=RepairType.ADD_CONFIRMATION_REQUIREMENT,
            )
        ]

    return [
        _result(
            satisfied=True,
            effect=FailureEffect.FAIL_CLOSED,
            reason_code="high_risk_confidence_verified",
            detail=(
                f"confidence_score={confidence} satisfies "
                f"hitl_escalation_threshold={hitl_threshold}; higher-precedence "
                "obligations remain authoritative."
            ),
        )
    ]


__all__ = [
    "CONFIRMATION_ID",
    "OBLIGATION_ID",
    "POLICY_ID",
    "evaluate_risk_confidence",
]
