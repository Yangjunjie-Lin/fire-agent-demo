from __future__ import annotations

from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from fire_agent_demo.runtime.stages.context.vision import VisionProviderConfig
from fire_agent_demo.runtime.stages.context.vision.errors import (
    VisionInputError,
    VisionPathSecurityError,
)
from fire_agent_demo.runtime.stages.context.vision.validation import load_image_input


def _media(path: str) -> dict[str, str]:
    return {
        "media_id": "m1",
        "media_type": "image",
        "source_type": "local_path",
        "path": path,
    }


@pytest.fixture
def png_bytes() -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (100, 80), "black").save(buffer, format="PNG")
    return buffer.getvalue()


@pytest.fixture
def config() -> VisionProviderConfig:
    return VisionProviderConfig(enabled=True, backend="mock")


def test_path_traversal_is_rejected(config, png_bytes, tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside.png"
    outside.write_bytes(png_bytes)
    with pytest.raises(VisionPathSecurityError):
        load_image_input(
            _media("..\\outside.png"), config=config, project_root=tmp_path
        )


def test_oversized_image_is_rejected(config, png_bytes, tmp_path: Path) -> None:
    path = tmp_path / "image.png"
    path.write_bytes(png_bytes)
    small_limit = config.__class__(**{**config.to_dict(), "max_file_size_mb": 0.000001})
    with pytest.raises(VisionInputError):
        load_image_input(_media(str(path)), config=small_limit, project_root=tmp_path)


def test_decompression_bomb_guard_is_fail_closed(
    config, png_bytes, tmp_path: Path, monkeypatch
) -> None:
    path = tmp_path / "image.png"
    path.write_bytes(png_bytes)
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 10)
    with pytest.raises(VisionInputError):
        load_image_input(_media(str(path)), config=config, project_root=tmp_path)


def test_non_image_and_fake_extension_are_rejected(
    config, tmp_path: Path, png_bytes
) -> None:
    text_path = tmp_path / "text.png"
    text_path.write_text("not an image", encoding="utf-8")
    with pytest.raises(VisionInputError):
        load_image_input(_media(str(text_path)), config=config, project_root=tmp_path)
    fake_path = tmp_path / "fake.jpg"
    fake_path.write_bytes(png_bytes)
    with pytest.raises(VisionInputError):
        load_image_input(_media(str(fake_path)), config=config, project_root=tmp_path)


def test_exif_is_not_promoted_to_structured_metadata(config, tmp_path: Path) -> None:
    path = tmp_path / "with_exif.jpg"
    image = Image.new("RGB", (20, 20), "red")
    exif = image.getexif()
    exif[270] = "private-path=/secret/user/photo.jpg"
    image.save(path, format="JPEG", exif=exif.tobytes())
    validated = load_image_input(
        _media(str(path)), config=config, project_root=tmp_path
    )
    assert validated.quality_flags == ()
    assert not hasattr(validated, "exif")
