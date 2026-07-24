from __future__ import annotations

from typing import Any, NotRequired, TypedDict


RISK_WEIGHTS: dict[str, float] = {
    "life_safety": 0.35,
    "rule_severity": 0.25,
    "dynamic_hazard": 0.25,
    "resource_constraint": 0.15,
}


CONFIDENCE_WEIGHTS: dict[str, float] = {
    "evidence_support": 0.30,
    "dynamic_state_confidence": 0.25,
    "freshness": 0.25,
    "human_confirmation": 0.20,
}


RISK_LEVEL_THRESHOLDS: tuple[tuple[float, str], ...] = (
    (0.75, "critical"),
    (0.55, "high"),
    (0.30, "medium"),
    (0.0, "low"),
)


CONFIDENCE_LEVEL_THRESHOLDS: tuple[tuple[float, str], ...] = (
    (0.75, "high"),
    (0.50, "medium"),
    (0.25, "low"),
    (0.0, "very_low"),
)


class AssessmentFactor(TypedDict):
    factor: str
    score: float
    weight: float
    reason: str
    effective_increment: NotRequired[float]
    aggregation: NotRequired[str]
    contribution_model: NotRequired[str]
    source_observation_id: NotRequired[str | None]
    source_observation_ids: NotRequired[list[str]]
    dominant_observation_id: NotRequired[str | None]
    raw_model_confidence: NotRequired[float | None]
    configured_contribution: NotRequired[float]


class RiskConfidenceAssessment(TypedDict):
    stage: str
    mode: str
    risk_severity_score: float
    risk_level: str
    confidence_score: float
    confidence_level: str
    risk_factors: list[AssessmentFactor]
    confidence_factors: list[AssessmentFactor]
    hazard_flags: list[str]
    uncertainty_flags: list[str]
    all_risk_signals: list[str]
    decision_gate: str


def clamp_score(value: Any) -> float:
    if isinstance(value, bool):
        return 1.0 if value else 0.0

    if not isinstance(value, int | float):
        return 0.0

    return max(0.0, min(1.0, float(value)))


def classify_score(
    score: float,
    thresholds: tuple[tuple[float, str], ...],
) -> str:
    score = clamp_score(score)

    for threshold, label in thresholds:
        if score >= threshold:
            return label

    return thresholds[-1][1]
