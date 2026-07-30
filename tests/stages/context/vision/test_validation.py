from __future__ import annotations

from pathlib import Path

import pytest

from fire_agent_demo.runtime.stages.context.vision.errors import (
    VisionInputError,
    VisionPathSecurityError,
)
from fire_agent_demo.runtime.stages.context.vision.validation import load_image_input


def test_corrupted_image_is_rejected(config, tmp_path: Path) -> None:
    path = tmp_path / "bad.png"
    path.write_bytes(b"not an image")
    with pytest.raises(VisionInputError):
        load_image_input(
            {
                "media_id": "bad",
                "media_type": "image",
                "source_type": "local_path",
                "path": str(path),
            },
            config=config,
            project_root=tmp_path,
        )


def test_symlink_escape_is_rejected(config, png_bytes, tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside.png"
    outside.write_bytes(png_bytes)
    link = tmp_path / "link.png"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("symlink creation unavailable")
    with pytest.raises(VisionPathSecurityError):
        load_image_input(
            {
                "media_id": "link",
                "media_type": "image",
                "source_type": "local_path",
                "path": str(link),
            },
            config=config,
            project_root=tmp_path,
        )


def test_extension_mime_mismatch_is_rejected(config, png_bytes, tmp_path: Path) -> None:
    path = tmp_path / "image.jpg"
    path.write_bytes(png_bytes)
    with pytest.raises(VisionInputError):
        load_image_input(
            {
                "media_id": "m",
                "media_type": "image",
                "source_type": "local_path",
                "path": str(path),
                "mime_type": "image/jpeg",
            },
            config=config,
            project_root=tmp_path,
        )
