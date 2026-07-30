from __future__ import annotations

from fire_agent_demo.runtime.stages.context.vision.projection import (
    build_visual_observation_summary,
)


def test_projection_is_deterministic_and_non_authoritative() -> None:
    observation = {
        "status": "ok",
        "summary": {
            "fire_state": "detected",
            "fire_detection_count": 1,
            "max_fire_confidence": 0.91,
            "smoke_state": "not_detected",
            "smoke_detection_count": 0,
            "max_smoke_confidence": None,
        },
    }
    first = build_visual_observation_summary(observation)
    assert first == build_visual_observation_summary(observation)
    assert "0.91" in first
    assert "风险" not in first
    assert "建议" not in first


def test_failure_projection_does_not_claim_no_fire() -> None:
    text = build_visual_observation_summary(
        {
            "status": "timeout",
            "assurance": {"uncertainty_reasons": ["model_inference_timeout"]},
        }
    )
    assert "不可用" in text
    assert "不能依据该图片确认或排除" in text
