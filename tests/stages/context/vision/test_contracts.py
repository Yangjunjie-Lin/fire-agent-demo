from __future__ import annotations

import json

from fire_agent_demo.runtime.stages.context.vision import MockFireVisionAdapter
from fire_agent_demo.runtime.stages.context.vision import VisionProviderConfig
from fire_agent_demo.runtime.stages.context.vision.provider import (
    run_visual_observation_provider,
)


def test_default_config_is_disabled_and_safe() -> None:
    config = VisionProviderConfig()
    assert config.enabled is False
    assert config.backend == "mock"
    assert config.real_world_execution_allowed is False
    assert config.allow_persist is False


def test_primary_class_mapping_is_smoke_then_fire() -> None:
    config = VisionProviderConfig.from_mapping(
        {"model": {"class_mapping": {"0": "smoke", "1": "fire"}}}
    )
    assert dict(config.class_mapping) == {0: "smoke", 1: "fire"}


def test_visual_observation_serialization_is_stable(
    config, png_bytes, fire_prediction
) -> None:
    media = [
        {
            "media_id": "m1",
            "media_type": "image",
            "source_type": "bytes",
            "bytes": png_bytes,
        }
    ]
    first = run_visual_observation_provider(
        media,
        config=config,
        adapter=MockFireVisionAdapter({"m1": fire_prediction}),
    )["observations"][0]
    second = run_visual_observation_provider(
        media,
        config=config,
        adapter=MockFireVisionAdapter({"m1": fire_prediction}),
    )["observations"][0]
    assert json.dumps(first, sort_keys=True, separators=(",", ":")) == json.dumps(
        second, sort_keys=True, separators=(",", ":")
    )
