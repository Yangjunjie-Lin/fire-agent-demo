from __future__ import annotations

import json
from pathlib import Path

import pytest

from fire_agent_demo.runtime.stages.context.vision import VisionProviderConfig
from fire_agent_demo.runtime.stages.context.vision.errors import VisionModelUnavailable
from fire_agent_demo.runtime.stages.context.vision.ultralytics_adapter import (
    UltralyticsFireVisionAdapter,
)
from scripts.vision.prepare_fire_detection_model import main as prepare_model_manifest


REPO_ROOT = Path(__file__).resolve().parents[3]


def test_weight_hash_mismatch_fails_before_backend_import(tmp_path: Path) -> None:
    weights = tmp_path / "untrusted.pt"
    weights.write_bytes(b"not a model")
    config = VisionProviderConfig(
        enabled=True,
        backend="ultralytics_yolo",
        weights_path=str(weights),
        weights_sha256="0" * 64,
    )
    adapter = UltralyticsFireVisionAdapter(config=config, project_root=tmp_path)
    with pytest.raises(VisionModelUnavailable, match="SHA-256"):
        adapter.load()


def test_vision_runtime_has_no_network_alert_or_device_client() -> None:
    vision_root = (
        REPO_ROOT
        / "src"
        / "fire_agent_demo"
        / "runtime"
        / "stages"
        / "context"
        / "vision"
    )
    source = "\n".join(
        path.read_text(encoding="utf-8") for path in vision_root.glob("*.py")
    ).lower()
    for forbidden in (
        "import requests",
        "urllib.request",
        "smtplib",
        "videocapture",
        "rtsp://",
    ):
        assert forbidden not in source


def test_hard_negative_manifest_is_metadata_only_and_complete() -> None:
    payload = json.loads(
        (
            REPO_ROOT / "tests" / "fixtures" / "vision" / "hard_negative_manifest.json"
        ).read_text(encoding="utf-8")
    )
    categories = {item["category"] for item in payload["cases"]}
    assert categories == {
        "sunset",
        "sun",
        "red_light",
        "police_light",
        "red_neon",
        "welding_sparks",
        "stove",
        "candle",
        "warm_lighting",
        "red_clothing",
        "cloud",
        "fog",
        "steam",
        "dust",
        "normal_chimney_exhaust",
    }
    assert all(item["asset_committed"] is False for item in payload["cases"])


def test_review_documents_untrusted_pt_deserialization_risk() -> None:
    review = (REPO_ROOT / "docs" / "third_party" / "vision_model_review.md").read_text(
        encoding="utf-8"
    )
    assert "pickle" in review.lower()
    assert "untrusted" in review.lower()


def test_prepare_script_writes_hash_without_claiming_redistribution(
    tmp_path: Path,
) -> None:
    weights = tmp_path / "local.pt"
    weights.write_bytes(b"local research artifact")
    manifest = tmp_path / "manifest.json"
    assert (
        prepare_model_manifest(
            [
                "--weights",
                str(weights),
                "--manifest",
                str(manifest),
                "--license-status",
                "unverified",
            ]
        )
        == 0
    )
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    assert payload["weights_sha256"]
    assert payload["research_local_only"] is True
    assert payload["redistribution_verified"] is False
    assert payload["source_path_recorded"] is False
