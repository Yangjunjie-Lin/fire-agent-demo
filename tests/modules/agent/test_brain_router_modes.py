from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.agent.brain_router import (
    AGENT_BRAIN_MODE_ALIASES,
    SUPPORTED_AGENT_BRAIN_MODES,
    normalize_agent_brain_mode,
)


def test_llm_primary_works() -> None:
    assert normalize_agent_brain_mode("llm_primary") == "llm_primary"


def test_llm_alias_works() -> None:
    assert normalize_agent_brain_mode("llm") == "llm_primary"


@pytest.mark.parametrize(
    "mode",
    [
        "rule_based",
        "deterministic",
        "baseline",
        "rule",
        "rules",
        "deterministic_rule_based",
        "hybrid",
        "llm_hybrid",
        "hybrid_llm",
    ],
)
def test_removed_aliases_raise(mode: str) -> None:
    with pytest.raises(ValueError, match="Unsupported agent brain mode"):
        normalize_agent_brain_mode(mode)


def test_rule_based_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported agent brain mode"):
        normalize_agent_brain_mode("rule_based")


def test_deterministic_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported agent brain mode"):
        normalize_agent_brain_mode("deterministic")


def test_baseline_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported agent brain mode"):
        normalize_agent_brain_mode("baseline")


def test_error_message_lists_supported_modes() -> None:
    with pytest.raises(ValueError) as exc_info:
        normalize_agent_brain_mode("not_a_real_mode")

    message = str(exc_info.value)
    assert "Unsupported agent brain mode" in message
    for mode in sorted(SUPPORTED_AGENT_BRAIN_MODES):
        assert mode in message
    for alias in sorted(AGENT_BRAIN_MODE_ALIASES):
        assert alias in message


def test_allowed_aliases_map_to_llm_primary() -> None:
    for alias in (
        "llm",
        "llm_primary",
        "primary_llm",
        "agent_llm",
        "llm_agent_brain",
    ):
        assert normalize_agent_brain_mode(alias) == "llm_primary"
