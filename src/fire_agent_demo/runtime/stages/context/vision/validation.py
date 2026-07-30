"""Strict image and VisualObservation validation."""

from __future__ import annotations

import base64
import binascii
import hashlib
import io
import os
import warnings
from pathlib import Path, PureWindowsPath
from typing import Any, Mapping

from jsonschema import Draft202012Validator

from fire_agent_demo.runtime.stages.context.vision.contracts import (
    ValidatedImageInput,
    VisionProviderConfig,
)
from fire_agent_demo.runtime.stages.context.vision.errors import (
    VisionContractError,
    VisionInputError,
    VisionPathSecurityError,
)


FORMAT_EXTENSIONS = {"jpeg": {".jpg", ".jpeg"}, "png": {".png"}, "webp": {".webp"}}
FORMAT_MIME = {"jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}


def _pillow() -> Any:
    try:
        from PIL import Image, UnidentifiedImageError
    except (
        ImportError
    ) as exc:  # pragma: no cover - dependency is declared, guard is explicit
        raise VisionInputError(
            "Pillow is required for secure image validation"
        ) from exc
    return Image, UnidentifiedImageError


def _bytes_from_media(media: Mapping[str, Any]) -> bytes:
    has_bytes = "bytes" in media
    has_base64 = "bytes_base64" in media
    if has_bytes and has_base64:
        raise VisionInputError("media must provide bytes or bytes_base64, not both")
    if isinstance(media.get("bytes"), bytes):
        return media["bytes"]
    if isinstance(media.get("bytes"), bytearray):
        return bytes(media["bytes"])
    if has_bytes:
        raise VisionInputError("media bytes must be bytes or bytearray")
    encoded = media.get("bytes_base64")
    if isinstance(encoded, str):
        try:
            return base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error) as exc:
            raise VisionInputError("media bytes_base64 is invalid") from exc
    if has_base64:
        raise VisionInputError("media bytes_base64 must be a string")
    return b""


def _resolve_local_path(path_value: Any, *, project_root: Path) -> Path:
    if not isinstance(path_value, str) or not path_value.strip():
        raise VisionInputError("local_path media requires a path")
    windows = PureWindowsPath(path_value)
    if windows.drive and not Path(path_value).drive:
        raise VisionPathSecurityError(
            "Windows absolute or drive-relative image paths are not trusted"
        )
    if "\\" in path_value and windows.root and os.name != "nt":
        raise VisionPathSecurityError(
            "Windows absolute image paths are not trusted on this platform"
        )
    if "\\" in path_value and any(part == ".." for part in windows.parts):
        raw_parts = Path(path_value).parts
        if ".." not in raw_parts:
            raise VisionPathSecurityError(
                "Windows-style image path escapes the configured project root"
            )
    raw = Path(path_value)
    if raw.is_absolute():
        candidate = raw
    else:
        candidate = project_root / raw
    try:
        resolved = candidate.resolve(strict=True)
        root = project_root.resolve(strict=True)
    except FileNotFoundError as exc:
        raise VisionInputError("image path does not exist") from exc
    if not resolved.is_file():
        raise VisionInputError("image path is not a regular file")
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise VisionPathSecurityError(
            "image path escapes the configured project root"
        ) from exc
    return resolved


def _decode_and_validate(
    raw: bytes, *, media: Mapping[str, Any], config: VisionProviderConfig
) -> tuple[int, int, str, tuple[str, ...]]:
    if not raw:
        raise VisionInputError("image is empty")
    max_bytes = int(config.max_file_size_mb * 1024 * 1024)
    if len(raw) > max_bytes:
        raise VisionInputError("image exceeds max_file_size_mb")
    Image, UnidentifiedImageError = _pillow()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            with Image.open(io.BytesIO(raw)) as image:
                width, height = image.size
                actual_format = str(image.format or "").lower()
                if actual_format == "jpg":
                    actual_format = "jpeg"
                if (
                    actual_format not in config.allowed_formats
                    or actual_format not in FORMAT_MIME
                ):
                    raise VisionInputError("unsupported image format")
                if (
                    width <= 0
                    or height <= 0
                    or width > config.max_width
                    or height > config.max_height
                ):
                    raise VisionInputError("image dimensions exceed configured limits")
                if width * height > config.max_total_pixels:
                    raise VisionInputError("image pixel count exceeds configured limit")
                claimed_mime = str(media.get("mime_type") or "").lower()
                if claimed_mime and claimed_mime != FORMAT_MIME[actual_format]:
                    raise VisionInputError("declared MIME does not match image format")
                path_value = media.get("path")
                if isinstance(path_value, str) and path_value:
                    suffixes = FORMAT_EXTENSIONS[actual_format]
                    if Path(path_value).suffix.lower() not in suffixes:
                        raise VisionInputError(
                            "image extension does not match its actual format"
                        )
                image.verify()
        # Reopen after verify so decoder reads pixels without retaining EXIF or paths.
        with Image.open(io.BytesIO(raw)) as image:
            image.load()
    except VisionInputError:
        raise
    except Exception as exc:  # noqa: BLE001
        if isinstance(exc, VisionInputError):
            raise
        raise VisionInputError("image is corrupted or cannot be decoded") from exc
    return width, height, actual_format, ()


def load_image_input(
    media: Mapping[str, Any],
    *,
    config: VisionProviderConfig,
    project_root: Path,
) -> ValidatedImageInput:
    """Load and validate a local image or in-memory bytes without persistence."""
    if not isinstance(media, Mapping):
        raise VisionInputError("media item must be an object")
    if media.get("media_type") != "image":
        raise VisionInputError("only image media is supported")
    media_id_value = media.get("media_id")
    media_id = str(media_id_value).strip() if isinstance(media_id_value, str) else ""
    if not media_id:
        raise VisionInputError("media_id is required")
    source_type = str(media.get("source_type") or "").strip().lower()
    if source_type not in {"local_path", "bytes", "fixture"}:
        raise VisionInputError("source_type must be local_path, bytes, or fixture")
    if source_type == "local_path":
        if "bytes" in media or "bytes_base64" in media:
            raise VisionInputError("local_path media cannot include in-memory bytes")
        path = _resolve_local_path(media.get("path"), project_root=project_root)
        raw = path.read_bytes()
    else:
        if media.get("path"):
            raise VisionInputError("in-memory media cannot include a local path")
        raw = _bytes_from_media(media)
    width, height, image_format, quality_flags = _decode_and_validate(
        raw, media=media, config=config
    )
    return ValidatedImageInput(
        media_id=media_id,
        media_type="image",
        source_type=source_type,
        source_sha256=hashlib.sha256(raw).hexdigest(),
        image_bytes=raw,
        width=width,
        height=height,
        image_format=image_format,
        captured_at=(str(media["captured_at"]) if media.get("captured_at") else None),
        quality_flags=quality_flags,
    )


def validate_visual_observation(observation: Mapping[str, Any]) -> dict[str, Any]:
    """Validate and return a detached observation as the only machine contract."""
    if not isinstance(observation, Mapping):
        raise VisionContractError("visual observation must be an object")
    schema_path = (
        Path(__file__).resolve().parents[6]
        / "schemas"
        / "visual_observation_v1.schema.json"
    )
    try:
        import json

        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        Draft202012Validator(schema).validate(dict(observation))
    except Exception as exc:  # noqa: BLE001
        raise VisionContractError(
            f"VisualObservationV1 schema validation failed: {exc}"
        ) from exc
    return dict(observation)


__all__ = ["load_image_input", "validate_visual_observation"]
