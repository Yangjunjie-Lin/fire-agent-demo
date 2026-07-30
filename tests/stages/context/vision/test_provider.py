from __future__ import annotations

from fire_agent_demo.runtime.stages.context.vision.contracts import RawVisionPrediction
from fire_agent_demo.runtime.stages.context.vision.mock_adapter import (
    MockFireVisionAdapter,
)
from fire_agent_demo.runtime.stages.context.vision.provider import (
    run_visual_observation_provider,
)


def test_no_detection_is_not_detected_not_unknown(config, png_bytes) -> None:
    result = run_visual_observation_provider(
        [
            {
                "media_id": "m1",
                "media_type": "image",
                "source_type": "bytes",
                "bytes": png_bytes,
            }
        ],
        config=config,
        adapter=MockFireVisionAdapter(
            {"m1": RawVisionPrediction(width=100, height=80)}
        ),
    )
    observation = result["observations"][0]
    assert observation["status"] == "no_detection"
    assert observation["summary"]["fire_state"] == "not_detected"
    assert observation["summary"]["smoke_state"] == "not_detected"


def test_model_missing_is_unknown_not_no_fire(config, png_bytes) -> None:
    result = run_visual_observation_provider(
        [
            {
                "media_id": "m1",
                "media_type": "image",
                "source_type": "bytes",
                "bytes": png_bytes,
            }
        ],
        config=config,
        adapter=MockFireVisionAdapter(load_error=RuntimeError("missing")),
    )
    observation = result["observations"][0]
    assert observation["status"] == "unavailable"
    assert observation["summary"]["fire_state"] == "unknown"
    assert observation["summary"]["smoke_state"] == "unknown"


def test_fire_only_smoke_is_unsupported(config, png_bytes) -> None:
    from fire_agent_demo.runtime.stages.context.vision.contracts import (
        VisionProviderConfig,
    )

    fire_only = VisionProviderConfig(
        enabled=True, backend="mock", class_mapping={0: "fire"}
    )
    result = run_visual_observation_provider(
        [
            {
                "media_id": "m1",
                "media_type": "image",
                "source_type": "bytes",
                "bytes": png_bytes,
            }
        ],
        config=fire_only,
        adapter=MockFireVisionAdapter(
            {"m1": RawVisionPrediction(width=100, height=80)}
        ),
    )
    assert result["observations"][0]["summary"]["smoke_state"] == "unsupported"
