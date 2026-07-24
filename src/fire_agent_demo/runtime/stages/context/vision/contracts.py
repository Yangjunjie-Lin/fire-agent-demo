"""Project-owned contracts at the boundary of third-party detectors.

Ultralytics objects never leave the adapter. The provider and all downstream
stages consume only these small, JSON-serializable records.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Mapping, Protocol, TypeAlias


ImageInput: TypeAlias = "ValidatedImageInput"


@dataclass(frozen=True, slots=True)
class ValidatedImageInput:
    media_id: str
    media_type: str
    source_type: str
    source_sha256: str
    image_bytes: bytes
    width: int
    height: int
    image_format: str
    captured_at: str | None = None
    quality_flags: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class RawDetection:
    class_id: int
    confidence: float
    bbox_xyxy_px: tuple[float, float, float, float]


@dataclass(frozen=True, slots=True)
class RawVisionPrediction:
    detections: tuple[RawDetection, ...] = ()
    width: int | None = None
    height: int | None = None
    input_width: int = 640
    input_height: int = 640
    device: str = "cpu"
    latency_ms: float = 0.0
    model_load_cached: bool = False
    model_load_mode: str = "not_applicable"
    model_load_count: int = 0
    model_version: str = "pinned-version"


@dataclass(frozen=True, slots=True)
class ModelHealth:
    available: bool
    status: str
    backend: str
    model_id: str
    detail: str = ""


class FireVisionModelAdapter(Protocol):
    def load(self) -> None:
        """Load a local model without downloading or contacting a network."""

    def predict(self, image: ValidatedImageInput) -> RawVisionPrediction:
        """Return project-owned raw detections only."""

    def healthcheck(self) -> ModelHealth:
        """Return a non-throwing readiness summary."""

    def close(self) -> None:
        """Release backend resources."""


@dataclass(frozen=True, slots=True)
class VisionProviderConfig:
    schema_version: str = "fireagent.vision_provider_config.v1"
    enabled: bool = False
    backend: str = "mock"
    model_id: str = "dfire_yolov8n"
    weights_path: str | None = None
    weights_sha256: str | None = None
    class_mapping: Mapping[int, str] = field(
        default_factory=lambda: {0: "smoke", 1: "fire"}
    )
    model_version: str = "pinned-version"
    device: str = "cpu"
    input_size: int = 640
    confidence_thresholds: Mapping[str, float] = field(
        default_factory=lambda: {"fire": 0.35, "smoke": 0.35}
    )
    iou_threshold: float = 0.45
    timeout_seconds: float = 10.0
    max_detections: int = 100
    max_file_size_mb: float = 15.0
    max_width: int = 8192
    max_height: int = 8192
    max_total_pixels: int = 40_000_000
    allowed_formats: tuple[str, ...] = ("jpeg", "png", "webp")
    risk_policy: Mapping[str, Any] = field(default_factory=dict)
    persist_original_image: bool = False
    persist_annotated_image: bool = False
    include_absolute_path: bool = False
    real_world_execution_allowed: bool = False
    auto_alerts_enabled: bool = False
    external_notifications_enabled: bool = False
    allow_persist: bool = False

    @classmethod
    def from_mapping(cls, payload: Mapping[str, Any] | None) -> "VisionProviderConfig":
        raw = dict(payload or {})
        model = dict(raw.get("model") or {})
        inference = dict(raw.get("inference") or {})
        limits = dict(raw.get("input_limits") or {})
        output = dict(raw.get("output") or {})
        safety = dict(raw.get("safety") or {})
        confidence = dict(inference.get("confidence_threshold") or {})
        class_mapping = {
            int(key): str(value)
            for key, value in dict(model.get("class_mapping") or {}).items()
        }
        if not class_mapping:
            class_mapping = {0: "smoke", 1: "fire"}
        config = cls(
            schema_version=str(
                raw.get("schema_version") or "fireagent.vision_provider_config.v1"
            ),
            enabled=bool(raw.get("enabled", False)),
            backend=str(raw.get("backend") or "mock").lower(),
            model_id=str(model.get("model_id") or "dfire_yolov8n"),
            weights_path=(
                str(model["weights_path"]) if model.get("weights_path") else None
            ),
            weights_sha256=(
                str(model["weights_sha256"]) if model.get("weights_sha256") else None
            ),
            class_mapping=class_mapping,
            model_version=str(model.get("model_version") or "pinned-version"),
            device=str(inference.get("device") or "cpu"),
            input_size=int(inference.get("input_size") or 640),
            confidence_thresholds={
                "fire": float(confidence.get("fire", 0.35)),
                "smoke": float(confidence.get("smoke", 0.35)),
            },
            iou_threshold=float(inference.get("iou_threshold", 0.45)),
            timeout_seconds=float(inference.get("timeout_seconds", 10.0)),
            max_detections=int(inference.get("max_detections", 100)),
            max_file_size_mb=float(limits.get("max_file_size_mb", 15.0)),
            max_width=int(limits.get("max_width", 8192)),
            max_height=int(limits.get("max_height", 8192)),
            max_total_pixels=int(limits.get("max_total_pixels", 40_000_000)),
            allowed_formats=tuple(
                str(item).lower()
                for item in limits.get("allowed_formats", ("jpeg", "png", "webp"))
            ),
            risk_policy=dict(raw.get("risk_policy") or {}),
            persist_original_image=bool(output.get("persist_original_image", False)),
            persist_annotated_image=bool(output.get("persist_annotated_image", False)),
            include_absolute_path=bool(output.get("include_absolute_path", False)),
            real_world_execution_allowed=bool(
                safety.get("real_world_execution_allowed", False)
            ),
            auto_alerts_enabled=bool(safety.get("auto_alerts_enabled", False)),
            external_notifications_enabled=bool(
                safety.get("external_notifications_enabled", False)
            ),
            allow_persist=bool(safety.get("allow_persist", False)),
        )
        config.validate()
        return config

    def validate(self) -> None:
        if self.schema_version != "fireagent.vision_provider_config.v1":
            raise ValueError("unsupported vision provider config schema")
        if self.backend not in {"mock", "ultralytics_yolo"}:
            raise ValueError(f"unsupported vision backend: {self.backend}")
        if (
            self.input_size <= 0
            or self.timeout_seconds <= 0
            or self.max_detections <= 0
        ):
            raise ValueError("vision inference limits must be positive")
        if not 0.0 <= self.iou_threshold <= 1.0:
            raise ValueError("iou_threshold must be within [0, 1]")
        if any(
            not 0.0 <= float(value) <= 1.0
            for value in self.confidence_thresholds.values()
        ):
            raise ValueError("confidence thresholds must be within [0, 1]")
        if (
            self.max_file_size_mb <= 0
            or self.max_width <= 0
            or self.max_height <= 0
            or self.max_total_pixels <= 0
        ):
            raise ValueError("vision input limits must be positive")
        if (
            self.real_world_execution_allowed
            or self.auto_alerts_enabled
            or self.external_notifications_enabled
            or self.allow_persist
        ):
            raise ValueError("vision safety flags must remain false")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
