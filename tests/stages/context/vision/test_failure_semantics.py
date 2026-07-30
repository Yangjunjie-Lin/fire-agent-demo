from __future__ import annotations

import time

from fire_agent_demo.runtime.stages.context.vision.contracts import ModelHealth
from fire_agent_demo.runtime.stages.context.vision.provider import (
    run_visual_observation_provider,
)


def test_bad_image_never_becomes_no_detection(config) -> None:
    result = run_visual_observation_provider(
        [
            {
                "media_id": "bad",
                "media_type": "image",
                "source_type": "bytes",
                "bytes": b"bad",
            }
        ],
        config=config,
    )
    observation = result["observations"][0]
    assert observation["status"] == "invalid_input"
    assert observation["summary"]["fire_state"] == "unknown"
    assert observation["summary"]["smoke_state"] == "unknown"


class _SlowAdapter:
    def load(self) -> None:
        return None

    def predict(self, _image):
        time.sleep(0.05)
        raise AssertionError("late detector result must not be accepted")

    def healthcheck(self) -> ModelHealth:
        return ModelHealth(True, "ready", "mock", "slow")

    def close(self) -> None:
        return None


def test_timeout_is_unknown_not_no_detection(config, png_bytes) -> None:
    timed = config.__class__(**{**config.to_dict(), "timeout_seconds": 0.001})
    result = run_visual_observation_provider(
        [
            {
                "media_id": "slow",
                "media_type": "image",
                "source_type": "bytes",
                "bytes": png_bytes,
            }
        ],
        config=timed,
        adapter=_SlowAdapter(),
    )
    observation = result["observations"][0]
    assert observation["status"] == "timeout"
    assert observation["summary"]["fire_state"] == "unknown"
    assert observation["summary"]["smoke_state"] == "unknown"
