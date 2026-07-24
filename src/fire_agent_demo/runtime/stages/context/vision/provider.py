"""Canonical Visual Observation context provider."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Iterable, Mapping

import yaml

from fire_agent_demo.shared.paths import PROJECT_ROOT
from fire_agent_demo.runtime.stages.context.vision.contracts import (
    FireVisionModelAdapter,
    VisionProviderConfig,
)
from fire_agent_demo.runtime.stages.context.vision.errors import (
    VisionContractError,
    VisionInputError,
    VisionModelError,
    VisionModelUnavailable,
    VisionPathSecurityError,
    VisionTimeoutError,
)
from fire_agent_demo.runtime.stages.context.vision.model_adapter import (
    build_model_adapter,
)
from fire_agent_demo.runtime.stages.context.vision.normalizer import (
    build_failure_observation,
    normalize_prediction,
)
from fire_agent_demo.runtime.stages.context.vision.validation import load_image_input


def load_vision_provider_config(
    source: Path | str | Mapping[str, Any] | VisionProviderConfig | None,
) -> VisionProviderConfig:
    if isinstance(source, VisionProviderConfig):
        source.validate()
        return source
    if source is None:
        path = (
            PROJECT_ROOT / "configs" / "runtime" / "stages" / "vision_provider_v1.yaml"
        )
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    elif isinstance(source, Mapping):
        payload = dict(source)
    else:
        path = Path(source)
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(payload, Mapping):
        raise ValueError("vision provider config must be a YAML object")
    return VisionProviderConfig.from_mapping(payload)


def _predict_with_timeout(
    adapter: FireVisionModelAdapter,
    image: Any,
    timeout_seconds: float,
) -> Any:
    isolated_predict = getattr(adapter, "predict_with_timeout", None)
    if callable(isolated_predict):
        return isolated_predict(image, timeout_seconds)
    # Synchronous doubles are intentionally lightweight.  They cannot be
    # interrupted, so only classify an already-returned over-deadline call;
    # the real backend always exposes the process-isolated path above.
    started = time.perf_counter()
    try:
        result = adapter.predict(image)
    except Exception as exc:  # noqa: BLE001
        if time.perf_counter() - started > timeout_seconds:
            raise VisionTimeoutError("model inference timeout") from exc
        raise
    if time.perf_counter() - started > timeout_seconds:
        raise VisionTimeoutError("model inference timeout")
    return result


def _failure_status(exc: BaseException) -> tuple[str, str]:
    if isinstance(exc, VisionPathSecurityError):
        return "invalid_input", "image_path_security_violation"
    if isinstance(exc, VisionInputError):
        return "invalid_input", "image_input_validation_failed"
    if isinstance(exc, VisionTimeoutError):
        return "timeout", "model_inference_timeout"
    if isinstance(exc, VisionModelUnavailable):
        return "unavailable", "vision_model_unavailable"
    if isinstance(exc, (VisionModelError, VisionContractError)):
        return "model_error", "vision_model_or_contract_error"
    return "model_error", "unexpected_vision_provider_error"


def run_visual_observation_provider(
    media: Iterable[Mapping[str, Any]],
    *,
    config: Path | str | Mapping[str, Any] | VisionProviderConfig | None = None,
    adapter: FireVisionModelAdapter | None = None,
    project_root: Path = PROJECT_ROOT,
    close_adapter: bool = False,
) -> dict[str, Any]:
    """Return a deterministic bundle of strict VisualObservationV1 objects.

    Detector failures are data, not absence of fire. Every selected image gets
    one observation whose state is unknown/unavailable on failure.
    """
    resolved = load_vision_provider_config(config)
    image_media = [
        dict(item)
        for item in media
        if isinstance(item, Mapping) and str(item.get("media_type") or "") == "image"
    ]
    observations: list[dict[str, Any]] = []
    if not image_media:
        return {
            "schema_version": "fireagent.visual_observation_provider.v1",
            "status": "not_selected",
            "observations": [],
            "call_count": 0,
            "real_world_execution_allowed": False,
            "allow_persist": False,
        }

    owned_adapter = adapter is None
    detector = adapter
    load_error: BaseException | None = None
    if not resolved.enabled:
        load_error = VisionModelUnavailable(
            "vision provider is disabled by configuration"
        )
    else:
        try:
            detector = detector or build_model_adapter(
                resolved, project_root=project_root
            )
            detector.load()
        except Exception as exc:  # noqa: BLE001
            # Failure while making the model available is distinct from an
            # inference/contract failure: it cannot support a negative
            # observation and therefore remains explicitly unavailable.
            load_error = (
                exc
                if isinstance(exc, VisionModelUnavailable)
                else VisionModelUnavailable("vision model could not be loaded")
            )

    try:
        for item in image_media:
            started = time.perf_counter()
            validated = None
            try:
                validated = load_image_input(
                    item, config=resolved, project_root=project_root
                )
                if load_error is not None:
                    raise load_error
                if detector is None:
                    raise VisionModelUnavailable("vision detector was not constructed")
                prediction = _predict_with_timeout(
                    detector, validated, resolved.timeout_seconds
                )
                observation = normalize_prediction(validated, prediction, resolved)
            except Exception as exc:  # noqa: BLE001
                status, reason = _failure_status(exc)
                observation = build_failure_observation(
                    media=item,
                    config=resolved,
                    status=status,
                    reason=reason,
                    source_sha256=validated.source_sha256 if validated else None,
                    image=validated,
                    latency_ms=(time.perf_counter() - started) * 1000.0,
                )
            observations.append(observation)
    finally:
        if detector is not None and (owned_adapter or close_adapter):
            detector.close()

    statuses = {item["status"] for item in observations}
    status = (
        "completed" if statuses <= {"ok", "no_detection"} else "completed_with_unknown"
    )
    return {
        "schema_version": "fireagent.visual_observation_provider.v1",
        "status": status,
        "observations": observations,
        "call_count": len(observations),
        "backend": resolved.backend,
        "model_id": resolved.model_id,
        "research_only": True,
        "real_world_execution_allowed": False,
        "allow_persist": False,
        "auto_alerts_enabled": False,
        "external_notifications_enabled": False,
    }


__all__ = ["load_vision_provider_config", "run_visual_observation_provider"]
