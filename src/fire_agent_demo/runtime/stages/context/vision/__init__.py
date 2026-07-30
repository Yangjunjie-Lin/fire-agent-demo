"""JSON-first fire/smoke visual observation context provider."""

from fire_agent_demo.runtime.stages.context.vision.contracts import (
    FireVisionModelAdapter,
    ModelHealth,
    RawDetection,
    RawVisionPrediction,
    ValidatedImageInput,
    VisionProviderConfig,
)
from fire_agent_demo.runtime.stages.context.vision.projection import (
    build_visual_observation_summary,
)
from fire_agent_demo.runtime.stages.context.vision.mock_adapter import (
    MockFireVisionAdapter,
)
from fire_agent_demo.runtime.stages.context.vision.ultralytics_adapter import (
    ProcessIsolatedUltralyticsAdapter,
)
from fire_agent_demo.runtime.stages.context.vision.provider import (
    load_vision_provider_config,
    run_visual_observation_provider,
)

__all__ = [
    "FireVisionModelAdapter",
    "ModelHealth",
    "RawDetection",
    "RawVisionPrediction",
    "ValidatedImageInput",
    "VisionProviderConfig",
    "build_visual_observation_summary",
    "MockFireVisionAdapter",
    "ProcessIsolatedUltralyticsAdapter",
    "load_vision_provider_config",
    "run_visual_observation_provider",
]
