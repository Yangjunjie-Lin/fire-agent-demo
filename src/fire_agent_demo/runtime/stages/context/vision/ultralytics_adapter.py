"""Spawn-isolated, local-only Ultralytics YOLO adapter."""

from __future__ import annotations

import hashlib
import io
import math
import socket
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Mapping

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
from fire_agent_demo.runtime.stages.context.vision.process_isolation import (
    IsolatedProcessClient,
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _verified_weights_path(payload: Mapping[str, Any]) -> Path:
    value = payload.get("weights_path")
    expected = str(payload.get("weights_sha256") or "").lower()
    if not isinstance(value, str) or not value or len(expected) != 64:
        raise VisionModelUnavailable(
            "real detector requires local weights_path and weights_sha256"
        )
    try:
        path = Path(value).resolve(strict=True)
    except FileNotFoundError as exc:
        raise VisionModelUnavailable("configured detector weights do not exist") from exc
    if not path.is_file():
        raise VisionModelUnavailable("configured detector weights are not a file")
    if _sha256(path).lower() != expected:
        raise VisionModelUnavailable("detector weights SHA-256 does not match manifest")
    return path


@contextmanager
def _network_disabled() -> Iterator[None]:
    original_socket = socket.socket
    original_create_connection = socket.create_connection

    def blocked(*_args: Any, **_kwargs: Any) -> Any:
        raise OSError("network access is disabled in the vision worker")

    socket.socket = blocked  # type: ignore[assignment]
    socket.create_connection = blocked  # type: ignore[assignment]
    try:
        yield
    finally:
        socket.socket = original_socket  # type: ignore[assignment]
        socket.create_connection = original_create_connection


def _worker_error(connection: Any, exc: BaseException) -> None:
    connection.send(
        {
            "type": "error",
            "error_type": type(exc).__name__,
            "detail": str(exc),
        }
    )


def _ultralytics_worker(connection: Any, payload: dict[str, Any]) -> None:
    """Load and use the third-party model entirely inside the child process."""
    try:
        with _network_disabled():
            weights = _verified_weights_path(payload)
            try:
                from ultralytics import YOLO
            except ImportError as exc:
                raise VisionModelUnavailable(
                    "ultralytics is not installed; install the vision extra explicitly"
                ) from exc
            model = YOLO(str(weights), task="detect")
            connection.send({"type": "ready", "model_load_count": 1})
            prediction_count = 0
            while True:
                message = connection.recv()
                if not isinstance(message, dict):
                    _worker_error(connection, VisionModelError("invalid worker request"))
                    continue
                if message.get("op") == "close":
                    break
                if message.get("op") != "predict":
                    _worker_error(connection, VisionModelError("unknown worker operation"))
                    continue
                try:
                    from PIL import Image

                    source = Image.open(io.BytesIO(bytes(message["image_bytes"]))).convert(
                        "RGB"
                    )
                    started = time.perf_counter()
                    results = model.predict(
                        source=source,
                        imgsz=int(payload["input_size"]),
                        conf=float(payload["minimum_confidence"]),
                        iou=float(payload["iou_threshold"]),
                        device=str(payload["device"]),
                        max_det=int(payload["max_detections"]),
                        verbose=False,
                        save=False,
                        stream=False,
                    )
                    latency_ms = (time.perf_counter() - started) * 1000.0
                    if len(results) != 1:
                        raise VisionModelError(
                            "detector returned an unexpected result count"
                        )
                    boxes = getattr(results[0], "boxes", None)
                    if boxes is None:
                        boxes = []
                    if len(boxes) > int(payload["max_detections"]):
                        raise VisionModelError(
                            "detector exceeded the configured detection limit"
                        )
                    detections: list[dict[str, Any]] = []
                    for box in boxes:
                        class_id = int(box.cls.item())
                        confidence = float(box.conf.item())
                        coordinates = [
                            float(value) for value in box.xyxy[0].tolist()
                        ]
                        if len(coordinates) != 4 or not all(
                            math.isfinite(value) for value in coordinates
                        ):
                            raise VisionModelError(
                                "detector returned non-finite box coordinates"
                            )
                        detections.append(
                            {
                                "class_id": class_id,
                                "confidence": confidence,
                                "bbox_xyxy_px": coordinates,
                            }
                        )
                    was_cached = prediction_count > 0
                    prediction_count += 1
                    connection.send(
                        {
                            "type": "prediction",
                            "detections": detections,
                            "width": int(message["width"]),
                            "height": int(message["height"]),
                            "latency_ms": latency_ms,
                            "model_load_cached": was_cached,
                            "model_load_mode": "cached" if was_cached else "cold",
                            "model_load_count": 1,
                        }
                    )
                except Exception as exc:  # noqa: BLE001
                    _worker_error(connection, exc)
    except Exception as exc:  # noqa: BLE001
        try:
            _worker_error(connection, exc)
        except (BrokenPipeError, EOFError, OSError):
            pass
    finally:
        connection.close()


class ProcessIsolatedUltralyticsAdapter:
    """Keep model state in a bounded worker that can be killed on timeout."""

    def __init__(self, *, config: VisionProviderConfig, project_root: Path) -> None:
        self._config = config
        self._project_root = project_root.resolve()
        self._client: IsolatedProcessClient | None = None
        self._ready = False

    def _weights_path(self) -> Path:
        if not self._config.weights_path:
            raise VisionModelUnavailable(
                "real detector requires local weights_path and weights_sha256"
            )
        raw = Path(self._config.weights_path)
        path = raw if raw.is_absolute() else self._project_root / raw
        return _verified_weights_path(
            {
                "weights_path": str(path),
                "weights_sha256": self._config.weights_sha256,
            }
        )

    def _worker_payload(self, weights: Path) -> dict[str, Any]:
        return {
            "weights_path": str(weights),
            "weights_sha256": str(self._config.weights_sha256),
            "input_size": self._config.input_size,
            "minimum_confidence": min(self._config.confidence_thresholds.values()),
            "iou_threshold": self._config.iou_threshold,
            "device": self._config.device,
            "max_detections": self._config.max_detections,
        }

    def load(self) -> None:
        if self._ready and self._client is not None and self._client.is_alive:
            return
        weights = self._weights_path()
        client = IsolatedProcessClient(
            target=_ultralytics_worker,
            init_payload=self._worker_payload(weights),
        )
        client.start(self._config.timeout_seconds)
        self._client = client
        self._ready = True

    def predict_with_timeout(
        self, image: ValidatedImageInput, timeout_seconds: float
    ) -> RawVisionPrediction:
        if not self._ready or self._client is None:
            raise VisionModelUnavailable("detector worker is not loaded")
        message = self._client.request(
            {
                "op": "predict",
                "image_bytes": image.image_bytes,
                "width": image.width,
                "height": image.height,
            },
            timeout_seconds=timeout_seconds,
        )
        detections = tuple(
            RawDetection(
                class_id=int(item["class_id"]),
                confidence=float(item["confidence"]),
                bbox_xyxy_px=tuple(float(value) for value in item["bbox_xyxy_px"]),
            )
            for item in message.get("detections", [])
            if isinstance(item, dict)
        )
        return RawVisionPrediction(
            detections=detections,
            width=int(message["width"]),
            height=int(message["height"]),
            input_width=self._config.input_size,
            input_height=self._config.input_size,
            device=self._config.device,
            latency_ms=float(message["latency_ms"]),
            model_load_cached=bool(message["model_load_cached"]),
            model_load_mode=str(message["model_load_mode"]),
            model_load_count=int(message["model_load_count"]),
            model_version=self._config.model_version,
        )

    def predict(self, image: ValidatedImageInput) -> RawVisionPrediction:
        return self.predict_with_timeout(image, self._config.timeout_seconds)

    def healthcheck(self) -> ModelHealth:
        available = bool(
            self._ready and self._client is not None and self._client.is_alive
        )
        return ModelHealth(
            available=available,
            status="ready" if available else "not_loaded",
            backend="ultralytics_yolo",
            model_id=self._config.model_id,
        )

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
        self._client = None
        self._ready = False


UltralyticsFireVisionAdapter = ProcessIsolatedUltralyticsAdapter

__all__ = [
    "ProcessIsolatedUltralyticsAdapter",
    "UltralyticsFireVisionAdapter",
]
