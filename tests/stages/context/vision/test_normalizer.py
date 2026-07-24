from __future__ import annotations

from fire_agent_demo.runtime.stages.context.vision.contracts import (
    RawDetection,
    RawVisionPrediction,
)
from fire_agent_demo.runtime.stages.context.vision.mock_adapter import (
    MockFireVisionAdapter,
)
from fire_agent_demo.runtime.stages.context.vision.provider import (
    run_visual_observation_provider,
)


def _media(png_bytes: bytes) -> list[dict]:
    return [
        {
            "media_id": "m1",
            "media_type": "image",
            "source_type": "bytes",
            "bytes": png_bytes,
        }
    ]


def test_fire_detection_and_bbox_normalization(
    config, png_bytes, fire_prediction
) -> None:
    result = run_visual_observation_provider(
        _media(png_bytes),
        config=config,
        adapter=MockFireVisionAdapter({"m1": fire_prediction}),
    )
    observation = result["observations"][0]
    assert observation["summary"]["fire_state"] == "detected"
    assert observation["summary"]["smoke_state"] == "not_detected"
    assert observation["detections"][0]["bbox_xyxy_normalized"] == [
        0.1,
        0.0625,
        0.7,
        0.75,
    ]
    assert observation["detections"][0]["area_ratio"] == 0.4125


def test_confidence_threshold_and_duplicate_are_deterministic(
    config, png_bytes
) -> None:
    prediction = RawVisionPrediction(
        detections=(
            RawDetection(1, 0.34, (0, 0, 10, 10)),
            RawDetection(1, 0.9, (0, 0, 10, 10)),
            RawDetection(1, 0.9, (0, 0, 10, 10)),
        ),
        width=100,
        height=80,
    )
    result = run_visual_observation_provider(
        _media(png_bytes),
        config=config,
        adapter=MockFireVisionAdapter({"m1": prediction}),
    )
    assert len(result["observations"][0]["detections"]) == 1


def test_fire_and_smoke_are_normalized_from_the_project_class_mapping(
    config, png_bytes
) -> None:
    prediction = RawVisionPrediction(
        detections=(
            RawDetection(0, 0.82, (0, 0, 20, 20)),
            RawDetection(1, 0.93, (30, 10, 80, 70)),
        ),
        width=100,
        height=80,
    )
    result = run_visual_observation_provider(
        _media(png_bytes),
        config=config,
        adapter=MockFireVisionAdapter({"m1": prediction}),
    )
    summary = result["observations"][0]["summary"]
    assert summary["fire_state"] == "detected"
    assert summary["smoke_state"] == "detected"
    assert summary["fire_detection_count"] == 1
    assert summary["smoke_detection_count"] == 1


def test_invalid_box_and_nonfinite_confidence_fail_closed(config, png_bytes) -> None:
    for prediction in (
        RawVisionPrediction((RawDetection(1, 0.9, (-1, 0, 10, 10)),), 100, 80),
        RawVisionPrediction((RawDetection(1, float("nan"), (0, 0, 10, 10)),), 100, 80),
    ):
        result = run_visual_observation_provider(
            _media(png_bytes),
            config=config,
            adapter=MockFireVisionAdapter({"m1": prediction}),
        )
        observation = result["observations"][0]
        assert observation["status"] == "model_error"
        assert observation["summary"]["fire_state"] == "unknown"


def test_unsupported_class_fails_closed(config, png_bytes) -> None:
    prediction = RawVisionPrediction((RawDetection(4, 0.9, (0, 0, 10, 10)),), 100, 80)
    result = run_visual_observation_provider(
        _media(png_bytes),
        config=config,
        adapter=MockFireVisionAdapter({"m1": prediction}),
    )
    observation = result["observations"][0]
    assert observation["status"] == "model_error"
    assert observation["summary"]["fire_state"] == "unknown"
    assert observation["summary"]["smoke_state"] == "unknown"


def test_adapter_cannot_bypass_max_detections(config, png_bytes) -> None:
    limited = config.__class__(**{**config.to_dict(), "max_detections": 1})
    prediction = RawVisionPrediction(
        detections=(
            RawDetection(1, 0.9, (0, 0, 10, 10)),
            RawDetection(1, 0.8, (10, 10, 20, 20)),
        ),
        width=100,
        height=80,
    )
    result = run_visual_observation_provider(
        _media(png_bytes),
        config=limited,
        adapter=MockFireVisionAdapter({"m1": prediction}),
    )
    assert result["observations"][0]["status"] == "model_error"
