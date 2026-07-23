from __future__ import annotations

from pathlib import Path

from fire_agent_demo.runtime.contracts.invariants import ALLOWED_LLM_CALLERS
from fire_agent_demo.runtime.stages.context.vision.contracts import VisionProviderConfig


REPO_ROOT = Path(__file__).resolve().parents[2]
VISION_ROOT = (
    REPO_ROOT / "src" / "fire_agent_demo" / "runtime" / "stages" / "context" / "vision"
)


def test_visual_provider_is_not_an_online_llm_stage() -> None:
    assert ALLOWED_LLM_CALLERS == frozenset({"agent_brain"})
    source = "\n".join(
        path.read_text(encoding="utf-8") for path in VISION_ROOT.glob("*.py")
    )
    assert "openai" not in source.lower()
    assert "anthropic" not in source.lower()
    assert "ultralytics" in source.lower()


def test_visual_config_cannot_enable_execution_alerts_or_persistence() -> None:
    config = VisionProviderConfig()
    assert config.real_world_execution_allowed is False
    assert config.allow_persist is False
    assert config.auto_alerts_enabled is False
    assert config.external_notifications_enabled is False


def test_vision_package_does_not_include_external_action_integrations() -> None:
    names = {path.name for path in VISION_ROOT.glob("*.py")}
    forbidden = {"email.py", "notifications.py", "camera.py", "rtsp.py", "alarms.py"}
    assert names.isdisjoint(forbidden)
