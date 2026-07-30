from __future__ import annotations

from fire_agent_demo.runtime.stages.context.fusion.evidence_registry import (
    build_evidence_registry,
)
from fire_agent_demo.runtime.stages.context.vision.contracts import (
    RawDetection,
    RawVisionPrediction,
    ValidatedImageInput,
    VisionProviderConfig,
)
from fire_agent_demo.runtime.stages.context.vision.mock_adapter import MockFireVisionAdapter
from fire_agent_demo.runtime.stages.context.vision.normalizer import normalize_prediction


def _visual(captured_at: str | None) -> dict:
    return {
        "observations": [
            {
                "observation_id": "vision_obs_0000000000000001",
                "status": "no_detection",
                "source": {
                    "captured_at": captured_at,
                    "source_sha256": "a" * 64,
                },
                "model": {"model_id": "mock"},
                "summary": {
                    "max_fire_confidence": None,
                    "max_smoke_confidence": None,
                },
                "assurance": {"uncertainty_reasons": []},
                "detections": [],
            }
        ]
    }


def test_missing_capture_time_is_unknown_not_fresh() -> None:
    registry = build_evidence_registry(
        visual_observations=_visual(None),
        evaluated_at="2026-01-01T00:00:00+00:00",
    )
    state = registry["states"][0]
    assert state["freshness"] == "unknown"
    assert state["freshness_assessable"] is False
    assert state["is_stale"] is None
    assert state["staleness_status"] == "unknown"


def test_freshness_uses_injected_evaluation_time_and_ttl() -> None:
    registry = build_evidence_registry(
        visual_observations=_visual("2025-12-31T23:59:45Z"),
        evaluated_at="2026-01-01T00:00:00+00:00",
        freshness_ttl_seconds=30,
    )
    state = registry["states"][0]
    assert state["freshness"] == "fresh"
    assert state["freshness_assessable"] is True
    assert state["is_stale"] is False
    assert state["evaluated_at"] == "2026-01-01T00:00:00+00:00"


def test_invalid_capture_time_is_retained_as_unknown() -> None:
    registry = build_evidence_registry(
        visual_observations=_visual("not-a-timestamp"),
        evaluated_at="2026-01-01T00:00:00+00:00",
    )
    state = registry["states"][0]
    assert state["freshness"] == "unknown"
    assert "invalid_captured_at_timestamp" in state["uncertainty"]


def test_mock_runtime_has_explicit_non_applicable_model_load_semantics() -> None:
    image = ValidatedImageInput("m1", "image", "fixture", "a" * 64, b"x", 1, 1, "png")
    prediction = MockFireVisionAdapter({"m1": RawVisionPrediction()})
    prediction.load()
    raw = prediction.predict(image)
    assert raw.model_load_cached is False
    assert raw.model_load_mode == "not_applicable"
    assert raw.model_load_count == 0


def test_normalizer_preserves_cold_and_cached_load_modes() -> None:
    image = ValidatedImageInput("m1", "image", "fixture", "a" * 64, b"x", 100, 80, "png")
    config = VisionProviderConfig(enabled=True, backend="mock")
    for cached, mode in ((False, "cold"), (True, "cached")):
        observation = normalize_prediction(
            image,
            RawVisionPrediction(
                detections=(RawDetection(1, 0.9, (0, 0, 10, 10)),),
                width=100,
                height=80,
                model_load_cached=cached,
                model_load_mode=mode,
                model_load_count=1,
            ),
            config,
        )
        assert observation["runtime"]["model_load_cached"] is cached
        assert observation["runtime"]["model_load_mode"] == mode
        assert observation["runtime"]["model_load_count"] == 1
