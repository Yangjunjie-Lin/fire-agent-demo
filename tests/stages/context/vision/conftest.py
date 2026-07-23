from __future__ import annotations

from io import BytesIO

import pytest
from PIL import Image

from fire_agent_demo.runtime.stages.context.vision import (
    RawDetection,
    RawVisionPrediction,
    VisionProviderConfig,
)


@pytest.fixture
def png_bytes() -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (100, 80), "black").save(buffer, format="PNG")
    return buffer.getvalue()


@pytest.fixture
def config() -> VisionProviderConfig:
    return VisionProviderConfig(
        enabled=True,
        backend="mock",
        risk_policy={
            "visual_risk_weight": 0.2,
            "visual_confidence_weight": 0.1,
            "fire_detection_score": 1.0,
            "smoke_detection_score": 0.75,
            "supported_observation_confidence_score": 0.85,
        },
    )


@pytest.fixture
def fire_prediction() -> RawVisionPrediction:
    return RawVisionPrediction(
        detections=(RawDetection(1, 0.91, (10, 5, 70, 60)),),
        width=100,
        height=80,
    )
