from __future__ import annotations

from typing import Any

from fire_agent_demo.runtime.stages.risk.service import (
    run_risk_confidence_assessment,
)


POLICY = {
    "visual_risk_weight": 0.2,
    "visual_confidence_weight": 0.1,
    "fire_detection_score": 1.0,
    "smoke_detection_score": 0.75,
    "supported_observation_confidence_score": 0.85,
}


def _observation(
    observation_id: str,
    *,
    status: str,
    fire_state: str,
    smoke_state: str,
    fire_confidence: float | None = None,
    smoke_confidence: float | None = None,
    provenance_complete: bool = True,
) -> dict[str, Any]:
    return {
        "observation_id": observation_id,
        "status": status,
        "summary": {
            "fire_state": fire_state,
            "smoke_state": smoke_state,
            "max_fire_confidence": fire_confidence,
            "max_smoke_confidence": smoke_confidence,
        },
        "assurance": {"provenance_complete": provenance_complete},
    }


def _assess(observations: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    if observations is not None:
        payload["visual_observation"] = {"observations": observations}
    return run_risk_confidence_assessment(payload, visual_risk_policy=POLICY)


def _visual_factor(result: dict[str, Any]) -> dict[str, Any]:
    return next(
        factor
        for factor in result["risk_factors"]
        if factor["factor"] == "visual_fire_detection"
    )


def test_visual_unavailable_never_reduces_base_risk() -> None:
    baseline = _assess()
    unavailable = _assess(
        [_observation("unavailable", status="unavailable", fire_state="unknown", smoke_state="unknown", provenance_complete=False)]
    )
    assert unavailable["risk_severity_score"] >= baseline["risk_severity_score"]
    assert unavailable["confidence_score"] <= baseline["confidence_score"]


def test_visual_timeout_and_model_error_never_reduce_base_risk() -> None:
    baseline = _assess()
    for status in ("timeout", "model_error", "invalid_input"):
        result = _assess(
            [_observation(status, status=status, fire_state="unknown", smoke_state="unknown", provenance_complete=False)]
        )
        assert result["risk_severity_score"] >= baseline["risk_severity_score"]
        assert result["confidence_score"] <= baseline["confidence_score"]


def test_no_detection_never_reduces_risk_or_relaxes_gate() -> None:
    baseline = _assess()
    no_detection = _assess(
        [_observation("none", status="no_detection", fire_state="not_detected", smoke_state="not_detected")]
    )
    assert no_detection["risk_severity_score"] >= baseline["risk_severity_score"]
    assert no_detection["confidence_score"] <= baseline["confidence_score"]
    assert no_detection["decision_gate"] == baseline["decision_gate"]
    assert "no_targets_above_threshold_does_not_exclude_fire" in _visual_factor(no_detection)["reason"]


def test_fire_and_smoke_are_not_lower_than_fire_only() -> None:
    fire = _assess(
        [_observation("fire", status="ok", fire_state="detected", smoke_state="not_detected", fire_confidence=0.91)]
    )
    fire_and_smoke = _assess(
        [_observation("both", status="ok", fire_state="detected", smoke_state="detected", fire_confidence=0.91, smoke_confidence=0.88)]
    )
    assert fire_and_smoke["risk_severity_score"] >= fire["risk_severity_score"]


def test_complete_supported_detection_can_add_bounded_confidence() -> None:
    baseline = _assess()
    fire = _assess(
        [_observation("fire", status="ok", fire_state="detected", smoke_state="not_detected", fire_confidence=0.91)]
    )
    assert fire["confidence_score"] >= baseline["confidence_score"]
    factor = next(
        item
        for item in fire["confidence_factors"]
        if item["factor"] == "visual_observation_assurance"
    )
    assert 0.0 < factor["effective_increment"] <= POLICY["visual_confidence_weight"]
