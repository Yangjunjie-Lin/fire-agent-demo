from __future__ import annotations

import pytest

from fire_agent_demo.runtime.stages.decision.agent_brain.runtime import (
    SUPPORTED_AGENT_BRAIN_MODES,
    run_agent_brain_with_mode,
    validate_agent_brain_mode,
)


MINIMAL_BEHAVIOR = {
    "structured_incident": {},
    "risk_level": "low",
    "rule_matches": {"matches": []},
    "evidence_results": {"matches": []},
    "tool_results": {},
}


def test_only_three_explicit_modes_are_supported() -> None:
    assert SUPPORTED_AGENT_BRAIN_MODES == {
        "deterministic",
        "llm_mock",
        "llm_api",
    }


@pytest.mark.parametrize("mode", ["off", "mock", "api", "llm_primary", "hybrid"])
def test_legacy_mode_names_are_rejected(mode: str) -> None:
    with pytest.raises(ValueError, match="agent_brain_mode"):
        validate_agent_brain_mode(mode)


def test_deterministic_mode_never_invokes_llm() -> None:
    result = run_agent_brain_with_mode(
        MINIMAL_BEHAVIOR,
        agent_brain_mode="deterministic",
    )
    assert result["agent_brain_mode"] == "deterministic"
    assert result["llm_status"] == "not_requested"
    assert result["fallback_used"] is False


def test_mock_mode_is_structured_and_constrained() -> None:
    result = run_agent_brain_with_mode(
        MINIMAL_BEHAVIOR,
        agent_brain_mode="llm_mock",
    )
    assert result["agent_brain_mode"] == "llm_mock"
    assert result["llm_status"] == "mock"
    assert isinstance(result["llm_decision"], dict)
    assert isinstance(result["llm_situation_assessment"], dict)
    assert result["decision_source"] == "validated_llm_decision"
    assert result["llm_validation_status"] == "passed"
    assert {
        item["action_id"] for item in result["candidate_actions"]
    }.issubset({item["action_id"] for item in result["action_catalog"]})
