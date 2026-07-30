from __future__ import annotations

from typing import Any

from fire_agent_demo.runtime.stages.risk.service import run_risk_confidence_assessment


POLICY = {
    "visual_risk_weight": 0.2,
    "visual_confidence_weight": 0.1,
    "fire_detection_score": 1.0,
    "smoke_detection_score": 0.75,
}


def _obs(
    observation_id: str,
    fire: str,
    smoke: str,
    *,
    status: str = "ok",
    fire_confidence: float | None = None,
    smoke_confidence: float | None = None,
) -> dict[str, Any]:
    return {
        "observation_id": observation_id,
        "status": status,
        "summary": {
            "fire_state": fire,
            "smoke_state": smoke,
            "max_fire_confidence": fire_confidence,
            "max_smoke_confidence": smoke_confidence,
        },
        "assurance": {"provenance_complete": status in {"ok", "no_detection"}},
    }


def _assess(observations: list[dict[str, Any]]) -> dict[str, Any]:
    return run_risk_confidence_assessment(
        {"visual_observation": {"observations": observations}},
        visual_risk_policy=POLICY,
    )


def _factor(result: dict[str, Any]) -> dict[str, Any]:
    return next(item for item in result["risk_factors"] if item["factor"] == "visual_fire_detection")


def test_multi_image_provenance_and_dominant_observation_are_explicit() -> None:
    result = _assess(
        [
            _obs("vision_obs_a", "not_detected", "detected", smoke_confidence=0.99),
            _obs("vision_obs_b", "detected", "not_detected", fire_confidence=0.91),
        ]
    )
    factor = _factor(result)
    assert factor["source_observation_ids"] == ["vision_obs_a", "vision_obs_b"]
    assert factor["dominant_observation_id"] == "vision_obs_b"
    assert factor["aggregation"] == "max_supported_visual_hazard"


def test_multi_image_aggregation_is_permutation_invariant() -> None:
    first = _assess(
        [
            _obs("vision_obs_a", "not_detected", "detected", smoke_confidence=0.99),
            _obs("vision_obs_b", "detected", "not_detected", fire_confidence=0.91),
        ]
    )
    second = _assess(
        [
            _obs("vision_obs_b", "detected", "not_detected", fire_confidence=0.91),
            _obs("vision_obs_a", "not_detected", "detected", smoke_confidence=0.99),
        ]
    )
    assert first["risk_severity_score"] == second["risk_severity_score"]
    assert _factor(first)["dominant_observation_id"] == _factor(second)["dominant_observation_id"]
    assert _factor(first)["source_observation_ids"] == _factor(second)["source_observation_ids"]


def test_equal_hazard_tie_break_is_stable_by_category_then_confidence_then_id() -> None:
    result = _assess(
        [
            _obs("vision_obs_z", "not_detected", "detected", smoke_confidence=0.99),
            _obs("vision_obs_a", "detected", "not_detected", fire_confidence=0.10),
        ]
    )
    assert _factor(result)["dominant_observation_id"] == "vision_obs_a"
