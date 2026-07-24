"""Deterministic detector double used by default CI and stage tests."""

from __future__ import annotations

from dataclasses import replace
from typing import Mapping

from fire_agent_demo.runtime.stages.context.vision.contracts import (
    ModelHealth,
    RawVisionPrediction,
    ValidatedImageInput,
)
from fire_agent_demo.runtime.stages.context.vision.errors import VisionModelUnavailable


class MockFireVisionAdapter:
    """Return explicit per-media fixtures; never invent a no-detection result."""

    def __init__(
        self,
        predictions: Mapping[str, RawVisionPrediction] | None = None,
        *,
        model_id: str = "mock_fire_vision",
        load_error: Exception | None = None,
        predict_error: Exception | None = None,
    ) -> None:
        self._predictions = dict(predictions or {})
        self._model_id = model_id
        self._load_error = load_error
        self._predict_error = predict_error
        self._loaded = False

    def load(self) -> None:
        if self._load_error is not None:
            raise self._load_error
        self._loaded = True

    def predict(self, image: ValidatedImageInput) -> RawVisionPrediction:
        if not self._loaded:
            raise VisionModelUnavailable("mock adapter is not loaded")
        if self._predict_error is not None:
            raise self._predict_error
        try:
            prediction = self._predictions[image.media_id]
            return replace(
                prediction,
                model_load_cached=False,
                model_load_mode="not_applicable",
                model_load_count=0,
            )
        except KeyError as exc:
            raise VisionModelUnavailable(
                "mock backend requires an explicit prediction fixture"
            ) from exc

    def healthcheck(self) -> ModelHealth:
        available = self._loaded and self._load_error is None
        return ModelHealth(
            available=available,
            status="ready" if available else "not_loaded",
            backend="mock",
            model_id=self._model_id,
        )

    def close(self) -> None:
        self._loaded = False


__all__ = ["MockFireVisionAdapter"]
