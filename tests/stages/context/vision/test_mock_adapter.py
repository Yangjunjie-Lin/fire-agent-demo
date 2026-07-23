from __future__ import annotations

import pytest

from fire_agent_demo.runtime.stages.context.vision.contracts import (
    RawVisionPrediction,
    ValidatedImageInput,
)
from fire_agent_demo.runtime.stages.context.vision.errors import VisionModelUnavailable
from fire_agent_demo.runtime.stages.context.vision.mock_adapter import (
    MockFireVisionAdapter,
)


def test_mock_requires_explicit_fixture() -> None:
    adapter = MockFireVisionAdapter()
    adapter.load()
    image = ValidatedImageInput("m1", "image", "fixture", "a" * 64, b"x", 1, 1, "png")
    with pytest.raises(VisionModelUnavailable):
        adapter.predict(image)


def test_mock_healthcheck_lifecycle() -> None:
    adapter = MockFireVisionAdapter({"m1": RawVisionPrediction()})
    assert adapter.healthcheck().available is False
    adapter.load()
    assert adapter.healthcheck().available is True
    adapter.close()
    assert adapter.healthcheck().available is False
