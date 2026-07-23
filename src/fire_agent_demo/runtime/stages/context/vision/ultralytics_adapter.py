"""Lazy local-only Ultralytics YOLO adapter.

The adapter intentionally has no URL support and sets ``download=False`` where
the library exposes it. A configured local weight file and SHA-256 are required.
"""

from __future__ import annotations

import hashlib
import io
import math
import time
from pathlib import Path
from typing import Any

from fire_agent_demo.runtime.stages.context.vision.contracts import (
    ModelHealth,
    RawDetection,
    RawVisionPrediction,
    ValidatedImageInput,
    VisionProviderConfig,
)
from fire_agent_demo.runtime.stages.context.vision.errors import (
    VisionModelError,
    VisionModelUnavailable,
)


class UltralyticsFireVisionAdapter:
    def __init__(self, *, config: VisionProviderConfig, project_root: Path) -> None:
        self._config = config
        self._project_root = project_root.resolve()
        self._model: Any = None
        self._loaded_once = False

    def _weights_path(self) -> Path:
        if not self._config.weights_path or not self._config.weights_sha256:
            raise VisionModelUnavailable(
                "real detector requires local weights_path and weights_sha256"
            )
        raw = Path(self._config.weights_path)
        path = raw if raw.is_absolute() else self._project_root / raw
        try:
            resolved = path.resolve(strict=True)
        except FileNotFoundError as exc:
            raise VisionModelUnavailable(
                "configured detector weights do not exist"
            ) from exc
        if not resolved.is_file():
            raise VisionModelUnavailable("configured detector weights are not a file")
        digest = hashlib.sha256(resolved.read_bytes()).hexdigest()
        if digest.lower() != self._config.weights_sha256.lower():
            raise VisionModelUnavailable(
                "detector weights SHA-256 does not match manifest"
            )
        return resolved

    def load(self) -> None:
        if self._model is not None:
            return
        weights = self._weights_path()
        try:
            from ultralytics import YOLO
        except ImportError as exc:
            raise VisionModelUnavailable(
                "ultralytics is not installed; install it explicitly for local research"
            ) from exc
        try:
            self._model = YOLO(str(weights), task="detect")
        except Exception as exc:  # noqa: BLE001
            raise VisionModelUnavailable(
                "local YOLO weights could not be loaded"
            ) from exc
        self._loaded_once = True

    def predict(self, image: ValidatedImageInput) -> RawVisionPrediction:
        if self._model is None:
            raise VisionModelUnavailable("detector is not loaded")
        try:
            from PIL import Image

            source = Image.open(io.BytesIO(image.image_bytes)).convert("RGB")
            started = time.perf_counter()
            results = self._model.predict(
                source=source,
                imgsz=self._config.input_size,
                conf=min(self._config.confidence_thresholds.values()),
                iou=self._config.iou_threshold,
                device=self._config.device,
                max_det=self._config.max_detections,
                verbose=False,
                save=False,
                stream=False,
            )
            latency_ms = (time.perf_counter() - started) * 1000.0
        except Exception as exc:  # noqa: BLE001
            raise VisionModelError("local detector inference failed") from exc
        if len(results) != 1:
            raise VisionModelError("detector returned an unexpected result count")
        result = results[0]
        raw_detections: list[RawDetection] = []
        boxes = getattr(result, "boxes", None)
        if boxes is None:
            boxes = []
        for box in boxes:
            try:
                class_id = int(box.cls.item())
                confidence = float(box.conf.item())
                coordinates = tuple(float(value) for value in box.xyxy[0].tolist())
            except Exception as exc:  # noqa: BLE001
                raise VisionModelError(
                    "detector returned an invalid box tensor"
                ) from exc
            if len(coordinates) != 4 or not all(
                math.isfinite(value) for value in coordinates
            ):
                raise VisionModelError("detector returned non-finite box coordinates")
            raw_detections.append(
                RawDetection(
                    class_id=class_id,
                    confidence=confidence,
                    bbox_xyxy_px=coordinates,
                )
            )
        return RawVisionPrediction(
            detections=tuple(raw_detections),
            width=image.width,
            height=image.height,
            input_width=self._config.input_size,
            input_height=self._config.input_size,
            device=self._config.device,
            latency_ms=latency_ms,
            model_load_cached=self._loaded_once,
            model_version=self._config.model_version,
        )

    def healthcheck(self) -> ModelHealth:
        return ModelHealth(
            available=self._model is not None,
            status="ready" if self._model is not None else "not_loaded",
            backend="ultralytics_yolo",
            model_id=self._config.model_id,
        )

    def close(self) -> None:
        self._model = None


__all__ = ["UltralyticsFireVisionAdapter"]
