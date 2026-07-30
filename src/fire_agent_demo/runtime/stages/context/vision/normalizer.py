"""Deterministic raw-detection to VisualObservationV1 normalization."""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any

from fire_agent_demo.runtime.stages.context.vision.contracts import (
    RawVisionPrediction,
    ValidatedImageInput,
    VisionProviderConfig,
)
from fire_agent_demo.runtime.stages.context.vision.errors import VisionModelError
from fire_agent_demo.runtime.stages.context.vision.validation import (
    validate_visual_observation,
)


FAILURE_STATUSES = {"unavailable", "invalid_input", "timeout", "model_error"}


def _stable_id(prefix: str, payload: Any) -> str:
    canonical = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return f"{prefix}_{hashlib.sha256(canonical.encode('utf-8')).hexdigest()[:16]}"


def _round(value: float) -> float:
    return round(float(value), 6)


def _validate_box(
    box: tuple[float, float, float, float], width: int, height: int
) -> tuple[float, float, float, float]:
    if len(box) != 4 or not all(
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        for value in box
    ):
        raise VisionModelError("bbox must contain four finite numeric values")
    x1, y1, x2, y2 = (float(value) for value in box)
    if x1 < 0 or y1 < 0 or x2 > width or y2 > height or x1 >= x2 or y1 >= y2:
        raise VisionModelError("bbox is outside image bounds or has invalid ordering")
    return x1, y1, x2, y2


def _states(
    *,
    status: str,
    supported_labels: set[str],
    fire_count: int,
    smoke_count: int,
) -> tuple[str, str]:
    if status in FAILURE_STATUSES:
        return (
            "unknown" if "fire" in supported_labels else "unsupported",
            "unknown" if "smoke" in supported_labels else "unsupported",
        )
    fire_state = (
        "detected"
        if fire_count
        else ("not_detected" if "fire" in supported_labels else "unsupported")
    )
    smoke_state = (
        "detected"
        if smoke_count
        else ("not_detected" if "smoke" in supported_labels else "unsupported")
    )
    return fire_state, smoke_state


def build_failure_observation(
    *,
    media: dict[str, Any],
    config: VisionProviderConfig,
    status: str,
    reason: str,
    source_sha256: str | None = None,
    image: ValidatedImageInput | None = None,
    latency_ms: float = 0.0,
) -> dict[str, Any]:
    if status not in FAILURE_STATUSES:
        raise ValueError("failure observation requires a failure status")
    supported = set(config.class_mapping.values())
    fire_state, smoke_state = _states(
        status=status,
        supported_labels=supported,
        fire_count=0,
        smoke_count=0,
    )
    source = {
        "media_id": str(media.get("media_id") or "image_unnamed"),
        "media_type": "image",
        "source_type": str(media.get("source_type") or "unknown"),
        "source_sha256": source_sha256,
        "captured_at": (
            str(media.get("captured_at")) if media.get("captured_at") else None
        ),
    }
    observation = {
        "schema_version": "fireagent.visual_observation.v1",
        "observation_id": _stable_id("vision_obs", [source, status, reason]),
        "status": status,
        "source": source,
        "model": _model_payload(config),
        "image": {
            "width": image.width if image else None,
            "height": image.height if image else None,
            "format": image.image_format if image else "unknown",
            "quality_flags": list(image.quality_flags if image else ()),
        },
        "detections": [],
        "summary": {
            "fire_state": fire_state,
            "smoke_state": smoke_state,
            "fire_detection_count": 0,
            "smoke_detection_count": 0,
            "max_fire_confidence": None,
            "max_smoke_confidence": None,
            "total_fire_area_ratio": 0.0,
            "total_smoke_area_ratio": 0.0,
        },
        "assurance": {
            "result": "unavailable",
            "provenance_complete": False,
            "uncertainty_reasons": [reason],
            "quality_warnings": [],
        },
        "runtime": {
            "latency_ms": _round(latency_ms),
            "model_load_cached": False,
            "model_load_mode": "unavailable",
            "model_load_count": 0,
        },
    }
    return validate_visual_observation(observation)


def _model_payload(
    config: VisionProviderConfig, prediction: RawVisionPrediction | None = None
) -> dict[str, Any]:
    return {
        "backend": config.backend,
        "model_id": config.model_id,
        "model_version": prediction.model_version
        if prediction
        else config.model_version,
        "weights_sha256": config.weights_sha256,
        "classes": [config.class_mapping[key] for key in sorted(config.class_mapping)],
        "class_mapping": {
            str(key): config.class_mapping[key] for key in sorted(config.class_mapping)
        },
        "device": prediction.device if prediction else config.device,
        "input_width": prediction.input_width if prediction else config.input_size,
        "input_height": prediction.input_height if prediction else config.input_size,
        "confidence_threshold": {
            "fire": float(config.confidence_thresholds["fire"]),
            "smoke": float(config.confidence_thresholds["smoke"]),
        },
        "iou_threshold": float(config.iou_threshold),
    }


def normalize_prediction(
    image: ValidatedImageInput,
    prediction: RawVisionPrediction,
    config: VisionProviderConfig,
) -> dict[str, Any]:
    width = image.width if prediction.width is None else prediction.width
    height = image.height if prediction.height is None else prediction.height
    if (
        not isinstance(width, int)
        or isinstance(width, bool)
        or not isinstance(height, int)
        or isinstance(height, bool)
        or width <= 0
        or height <= 0
    ):
        raise VisionModelError("detector result dimensions must be positive integers")
    if width != image.width or height != image.height:
        raise VisionModelError(
            "detector result dimensions do not match validated image"
        )
    normalized: list[dict[str, Any]] = []
    seen: set[tuple[Any, ...]] = set()
    try:
        raw_detections = list(prediction.detections)
    except TypeError as exc:
        raise VisionModelError("detector detections must be iterable") from exc
    if len(raw_detections) > config.max_detections:
        raise VisionModelError("detector exceeded the configured detection limit")
    for raw in raw_detections:
        if not hasattr(raw, "class_id") or not hasattr(raw, "confidence"):
            raise VisionModelError("detector returned an invalid detection record")
        if (
            not isinstance(raw.class_id, int)
            or isinstance(raw.class_id, bool)
            or raw.class_id < 0
        ):
            raise VisionModelError("class_id must be a non-negative integer")
        if raw.class_id not in config.class_mapping:
            raise VisionModelError(f"detector class_id {raw.class_id} is not mapped")
        label = str(config.class_mapping[raw.class_id])
        if label not in {"fire", "smoke"}:
            raise VisionModelError(f"unsupported detector label: {label}")
        confidence = float(raw.confidence)
        if not math.isfinite(confidence) or not 0.0 <= confidence <= 1.0:
            raise VisionModelError("confidence must be finite and within [0, 1]")
        if confidence < float(config.confidence_thresholds[label]):
            continue
        x1, y1, x2, y2 = _validate_box(raw.bbox_xyxy_px, width, height)
        normalized_box = (
            _round(x1 / width),
            _round(y1 / height),
            _round(x2 / width),
            _round(y2 / height),
        )
        area_ratio = _round(((x2 - x1) * (y2 - y1)) / (width * height))
        duplicate_key = (raw.class_id, _round(confidence), *normalized_box)
        if duplicate_key in seen:
            continue
        seen.add(duplicate_key)
        normalized.append(
            {
                "detection_id": "",
                "class_id": raw.class_id,
                "label": label,
                "confidence": _round(confidence),
                "bbox_xyxy_px": [_round(x1), _round(y1), _round(x2), _round(y2)],
                "bbox_xyxy_normalized": list(normalized_box),
                "area_ratio": area_ratio,
            }
        )
        if len(normalized) > config.max_detections:
            raise VisionModelError("normalized detections exceeded the configured limit")
    normalized.sort(
        key=lambda item: (
            item["label"],
            -item["confidence"],
            item["bbox_xyxy_normalized"],
        )
    )
    for index, item in enumerate(normalized, start=1):
        item["detection_id"] = f"det_{index:03d}"
    fire = [item for item in normalized if item["label"] == "fire"]
    smoke = [item for item in normalized if item["label"] == "smoke"]
    status = "ok" if normalized else "no_detection"
    fire_state, smoke_state = _states(
        status=status,
        supported_labels=set(config.class_mapping.values()),
        fire_count=len(fire),
        smoke_count=len(smoke),
    )
    source = {
        "media_id": image.media_id,
        "media_type": image.media_type,
        "source_type": image.source_type,
        "source_sha256": image.source_sha256,
        "captured_at": image.captured_at,
    }
    observation = {
        "schema_version": "fireagent.visual_observation.v1",
        "observation_id": _stable_id(
            "vision_obs", [source, normalized, config.model_id]
        ),
        "status": status,
        "source": source,
        "model": _model_payload(config, prediction),
        "image": {
            "width": image.width,
            "height": image.height,
            "format": image.image_format,
            "quality_flags": list(image.quality_flags),
        },
        "detections": normalized,
        "summary": {
            "fire_state": fire_state,
            "smoke_state": smoke_state,
            "fire_detection_count": len(fire),
            "smoke_detection_count": len(smoke),
            "max_fire_confidence": max(
                (item["confidence"] for item in fire), default=None
            ),
            "max_smoke_confidence": max(
                (item["confidence"] for item in smoke), default=None
            ),
            "total_fire_area_ratio": _round(
                min(1.0, sum(item["area_ratio"] for item in fire))
            ),
            "total_smoke_area_ratio": _round(
                min(1.0, sum(item["area_ratio"] for item in smoke))
            ),
        },
        "assurance": {
            "result": "supported",
            "provenance_complete": bool(
                image.source_sha256
                and (config.backend == "mock" or config.weights_sha256)
            ),
            "uncertainty_reasons": [],
            "quality_warnings": list(image.quality_flags),
        },
        "runtime": {
            "latency_ms": _round(prediction.latency_ms),
            "model_load_cached": bool(prediction.model_load_cached),
            "model_load_mode": str(prediction.model_load_mode),
            "model_load_count": int(prediction.model_load_count),
        },
    }
    return validate_visual_observation(observation)


__all__ = ["build_failure_observation", "normalize_prediction"]
