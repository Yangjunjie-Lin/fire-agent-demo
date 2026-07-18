from __future__ import annotations

import copy
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from fire_agent_demo.shared.paths import REPO_ROOT

SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.runtime.stages.input.incident_shell import prepare_incident_shell
from fire_agent_demo.runtime.stages.decision.agent_brain.service import run_agent_brain
from fire_agent_demo.runtime.stages.decision.agent_brain import llm_adapter as llm_brain
from fire_agent_demo.runtime.stages.input import canonicalize_input


def _payload_and_baseline() -> tuple[dict, dict]:
    payload = prepare_incident_shell(
        canonicalize_input(
            "Shopping-centre electrical room fire with smoke and possible trapped people."
        )
    )
    return payload, run_agent_brain(payload)


def test_mock_runtime_is_deterministic_and_never_touches_real_client() -> None:
    payload, baseline = _payload_and_baseline()
    baseline_snapshot = copy.deepcopy(baseline)

    with patch.object(
        llm_brain,
        "load_chat_model_config",
        side_effect=AssertionError("mock must not read API configuration"),
    ) as load_config:
        with patch.object(
            llm_brain,
            "create_chat_model_client",
            side_effect=AssertionError("mock must not construct the real client"),
        ) as create_client:
            first = llm_brain.run_llm_agent_brain(
                payload,
                baseline_brain=baseline,
                runtime_mode="mock",
            )
            second = llm_brain.run_llm_agent_brain(
                payload,
                baseline_brain=baseline,
                runtime_mode="mock",
            )

    load_config.assert_not_called()
    create_client.assert_not_called()
    assert first["llm_decision"] == second["llm_decision"]
    assert first["llm_situation_assessment"] == second["llm_situation_assessment"]
    assert first["situation_summary"] == baseline_snapshot["situation_summary"]
    assert first["llm_status"] == "mock"
    assert first["fallback_used"] is False
    assert first["llm_provider"] == "mock"
    assert first["llm_model"] == "constrained-deterministic-mock-v1"
    assert first["llm_usage"] is None
    assert first["decision_source"] == "validated_llm_decision"
    assert first["llm_validation_status"] == "passed"
    assert {
        item["action_id"] for item in first["candidate_actions"]
    }.issubset({item["action_id"] for item in first["action_catalog"]})
    assert first["blocked_actions"] == baseline_snapshot["blocked_actions"]
    assert first["missing_confirmations"] == baseline_snapshot["missing_confirmations"]
    assert baseline == baseline_snapshot


def test_off_runtime_skips_without_reading_config_or_constructing_client() -> None:
    payload, baseline = _payload_and_baseline()
    with patch.object(
        llm_brain,
        "load_chat_model_config",
        side_effect=AssertionError("off must not read API configuration"),
    ) as load_config:
        with patch.object(
            llm_brain,
            "create_chat_model_client",
            side_effect=AssertionError("off must not construct the real client"),
        ) as create_client:
            result = llm_brain.run_llm_agent_brain(
                payload,
                baseline_brain=baseline,
                runtime_mode="off",
            )

    load_config.assert_not_called()
    create_client.assert_not_called()
    assert result["llm_status"] == "skipped"
    assert result["fallback_used"] is False
    assert result["candidate_actions"] == baseline["candidate_actions"]


def test_only_explicit_api_runtime_reads_api_configuration() -> None:
    payload, baseline = _payload_and_baseline()
    with patch.object(
        llm_brain,
        "load_chat_model_config",
        return_value=None,
    ) as load_config:
        result = llm_brain.run_llm_agent_brain(
            payload,
            baseline_brain=baseline,
            runtime_mode="api",
        )
    load_config.assert_called_once_with(runtime_config=None)
    assert result["llm_status"] == "not_configured"
    assert result["fallback_used"] is True


def test_invalid_agent_brain_runtime_mode_is_rejected() -> None:
    payload, baseline = _payload_and_baseline()
    with pytest.raises(ValueError, match="Unsupported Agent Brain LLM runtime mode"):
        llm_brain.run_llm_agent_brain(
            payload,
            baseline_brain=baseline,
            runtime_mode="unexpected",
        )
