"""Adapter construction with no import-time model loading or network access."""

from __future__ import annotations

from pathlib import Path

from fire_agent_demo.runtime.stages.context.vision.contracts import (
    FireVisionModelAdapter,
    VisionProviderConfig,
)
from fire_agent_demo.runtime.stages.context.vision.errors import VisionModelUnavailable
from fire_agent_demo.runtime.stages.context.vision.mock_adapter import (
    MockFireVisionAdapter,
)


def build_model_adapter(
    config: VisionProviderConfig,
    *,
    project_root: Path,
) -> FireVisionModelAdapter:
    if config.backend == "mock":
        return MockFireVisionAdapter(model_id=config.model_id)
    if config.backend == "ultralytics_yolo":
        from fire_agent_demo.runtime.stages.context.vision.ultralytics_adapter import (
            ProcessIsolatedUltralyticsAdapter,
        )

        return ProcessIsolatedUltralyticsAdapter(
            config=config, project_root=project_root
        )
    raise VisionModelUnavailable(f"unsupported detector backend: {config.backend}")


__all__ = ["FireVisionModelAdapter", "build_model_adapter"]
