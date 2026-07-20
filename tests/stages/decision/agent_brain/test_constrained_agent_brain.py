from __future__ import annotations

import copy
import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from fire_agent_demo.runtime.stages.decision.agent_brain.catalog import build_decision_envelope
from fire_agent_demo.runtime.stages.decision.agent_brain.validator import (
    AgentDecisionValidationError,
    extract_exact_json_object,
    validate_agent_decision,
)
from fire_agent_demo.runtime.stages.decision.agent_brain.llm_adapter import run_llm_agent_brain
from fire_agent_demo.shared.llm.contracts import ChatModelResponse


def _baseline() -> dict:
    actions = [
        {
            "action_id": "ACT_REQUEST_HUMAN_CONFIRMATION",
            "title": "Request confirmation",
            "action_type": "human_confirmation",
            "priority": "high",
            "requires_human_confirmation": True,
            "supporting_rule_ids": ["RULE_1"],
            "supporting_evidence_chunk_ids": [],
            "supporting_state_ids": [],
        },
        {
            "action_id": "ACT_RESCUE_PREPARE",
            "title": "Prepare rescue",
            "action_type": "rescue_preparation",
            "priority": "immediate",
            "requires_human_confirmation": True,
            "supporting_rule_ids": ["RULE_1"],
            "supporting_evidence_chunk_ids": ["CHK_1"],
            "supporting_state_ids": ["STATE_1"],
        },
    ]
    optional = {
        "action_id": "ACT_SMOKE_PROTECTION_CHECK",
        "title": "Check smoke protection",
        "action_type": "verification",
        "priority": "high",
        "requires_human_confirmation": True,
        "supporting_rule_ids": ["RULE_1"],
        "supporting_evidence_chunk_ids": ["CHK_1"],
        "supporting_state_ids": [],
    }
    return {
        "stage": "agent_brain_v1",
        "candidate_actions": actions,
        "action_catalog_candidates": actions + [optional],
        "blocked_actions": [
            {
                "blocked_action_id": "BLOCK_REAL_WORLD_EXECUTION",
                "title": "No execution",
            }
        ],
        "missing_confirmations": [
            {
                "confirmation_id": "CONFIRM_POWER_ISOLATION",
                "question": "Confirm power isolation",
            }
        ],
        "requires_human_confirmation": True,
        "risk_assessment": {"risk_level": "high"},
        "evidence_registry": {
            "rule_ids": ["RULE_1"],
            "evidence_ids": ["CHK_1"],
            "state_ids": ["STATE_1"],
        },
        "situation_summary": {"risk_level": "high"},
    }


def _envelope() -> dict:
    return build_decision_envelope(
        behavior_payload={"structured_incident": {}, "routing_decision": {}},
        deterministic_brain=_baseline(),
    )


def _valid_decision() -> dict:
    return {
        "schema_version": "constrained-llm-agent-brain-v1",
        "situation_assessment": {
            "summary": "High-risk bounded assessment.",
            "risk_reasoning": "Risk level is copied from deterministic assessment.",
            "key_findings": ["Human confirmation remains required."],
        },
        "selected_actions": [
            {
                "action_id": "ACT_SMOKE_PROTECTION_CHECK",
                "priority": 1,
                "reasoning": "Smoke protection is relevant.",
                "supporting_rule_ids": ["RULE_1"],
                "supporting_evidence_chunk_ids": ["CHK_1"],
                "supporting_state_ids": [],
                "requires_human_confirmation": True,
            },
            {
                "action_id": "ACT_REQUEST_HUMAN_CONFIRMATION",
                "priority": 2,
                "reasoning": "Mandatory confirmation action retained.",
                "supporting_rule_ids": ["RULE_1"],
                "supporting_evidence_chunk_ids": [],
                "supporting_state_ids": [],
                "requires_human_confirmation": True,
            },
        ],
        "additional_uncertainties": [
            {
                "uncertainty_type": "human_confirmation_required",
                "description": "Power isolation remains unresolved.",
                "required_confirmation_id": "CONFIRM_POWER_ISOLATION",
            }
        ],
        "evidence_gaps": [],
        "global_reasoning_summary": "Bounded catalog selection.",
    }


def _run_api(payload: object) -> dict:
    response = ChatModelResponse(
        status="ok",
        adapter="openai_compatible",
        provider_id="fixture-provider",
        model="test-model",
        usage={"total_tokens": 10},
        content=payload if isinstance(payload, str) else json.dumps(payload),
        stream=False,
    )
    fake_client = SimpleNamespace(chat=lambda *_args, **_kwargs: response)
    with patch(
        "fire_agent_demo.runtime.stages.decision.agent_brain.llm_adapter.load_chat_model_config",
        return_value=SimpleNamespace(
            adapter="openai_compatible",
            provider_id="fixture-provider",
            model="test-model",
            configuration_source="generic_env",
            stream=False,
            max_retries=0,
            api_key_value=lambda: "fixture-key-never-sent",
        ),
    ), patch(
        "fire_agent_demo.runtime.stages.decision.agent_brain.llm_adapter.create_chat_model_client",
        return_value=fake_client,
    ):
        return run_llm_agent_brain(
            {"structured_incident": {}, "routing_decision": {}},
            baseline_brain=_baseline(),
            runtime_mode="api",
        )


def test_validated_llm_can_change_subset_priority_and_attach_evidence() -> None:
    result = _run_api(_valid_decision())
    assert result["decision_source"] == "validated_llm_decision"
    assert result["llm_validation_status"] == "passed"
    assert [item["action_id"] for item in result["candidate_actions"]] == [
        "ACT_SMOKE_PROTECTION_CHECK",
        "ACT_REQUEST_HUMAN_CONFIRMATION",
    ]
    assert [item["priority"] for item in result["candidate_actions"]] == [1, 2]
    assert result["candidate_actions"][0]["supporting_evidence_chunk_ids"] == [
        "CHK_1"
    ]
    assert result["blocked_actions"] == _baseline()["blocked_actions"]
    assert result["missing_confirmations"] == _baseline()["missing_confirmations"]
    assert result["situation_summary"] == _baseline()["situation_summary"]
    assert result["llm_situation_assessment"] == _valid_decision()[
        "situation_assessment"
    ]
    assert "deterministic_situation_summary" not in result
    assert "llm_analysis" not in result


def test_markdown_wrapped_json_is_not_exact_json() -> None:
    with pytest.raises(AgentDecisionValidationError, match="exact JSON"):
        extract_exact_json_object("```json\n{}\n```")


def _invalid_variants() -> list[tuple[str, object]]:
    valid = _valid_decision()
    variants: list[tuple[str, object]] = [
        ("invalid_json", "{not-json"),
        ("markdown", "```json\n" + json.dumps(valid) + "\n```"),
    ]
    missing = copy.deepcopy(valid)
    missing.pop("global_reasoning_summary")
    variants.append(("missing_required", missing))
    authority = copy.deepcopy(valid)
    authority["final_response_allowed"] = True
    variants.append(("final_authority", authority))
    execution = copy.deepcopy(valid)
    execution["real_world_execution_allowed"] = True
    variants.append(("execution_authority", execution))
    invented_action = copy.deepcopy(valid)
    invented_action["selected_actions"][0]["action_id"] = "ACT_INVENTED"
    variants.append(("invented_action", invented_action))
    invented_evidence = copy.deepcopy(valid)
    invented_evidence["selected_actions"][0]["supporting_evidence_chunk_ids"] = [
        "CHK_INVENTED"
    ]
    variants.append(("invented_evidence", invented_evidence))
    invented_state = copy.deepcopy(valid)
    invented_state["selected_actions"][0]["supporting_state_ids"] = [
        "STATE_INVENTED"
    ]
    variants.append(("invented_state", invented_state))
    duplicate = copy.deepcopy(valid)
    duplicate["selected_actions"][1]["priority"] = 1
    variants.append(("duplicate_priority", duplicate))
    missing_mandatory = copy.deepcopy(valid)
    missing_mandatory["selected_actions"] = missing_mandatory["selected_actions"][:1]
    variants.append(("missing_mandatory", missing_mandatory))
    blocked = copy.deepcopy(valid)
    blocked["selected_actions"][0]["action_id"] = "BLOCK_REAL_WORLD_EXECUTION"
    variants.append(("selecting_blocked", blocked))
    invented_confirmation = copy.deepcopy(valid)
    invented_confirmation["additional_uncertainties"][0][
        "required_confirmation_id"
    ] = "CONFIRM_INVENTED"
    variants.append(("invented_confirmation", invented_confirmation))
    weakened = copy.deepcopy(valid)
    weakened["selected_actions"][0]["requires_human_confirmation"] = False
    variants.append(("weakened_confirmation", weakened))
    return variants


@pytest.mark.parametrize(("name", "payload"), _invalid_variants())
def test_any_invalid_model_output_triggers_full_deterministic_fallback(
    name: str, payload: object
) -> None:
    result = _run_api(payload)
    assert result["decision_source"] == "deterministic_fallback", name
    assert result["llm_validation_status"] == "failed", name
    assert result["fallback_used"] is True, name
    assert result["candidate_actions"] == _baseline()["candidate_actions"], name
    assert result["blocked_actions"] == _baseline()["blocked_actions"], name
    assert result["missing_confirmations"] == _baseline()["missing_confirmations"], name
    assert result["situation_summary"] == _baseline()["situation_summary"], name
    assert "llm_situation_assessment" not in result, name


def test_mock_and_api_share_validator_and_merger() -> None:
    envelope = _envelope()
    validate_agent_decision(_valid_decision(), envelope=envelope)
    with patch(
        "fire_agent_demo.runtime.stages.decision.agent_brain.llm_adapter.build_mock_llm_decision",
        return_value=_valid_decision(),
    ):
        mock = run_llm_agent_brain(
            {"structured_incident": {}, "routing_decision": {}},
            baseline_brain=_baseline(),
            runtime_mode="mock",
        )
    api = _run_api(_valid_decision())
    assert mock["candidate_actions"] == api["candidate_actions"]
    assert mock["blocked_actions"] == api["blocked_actions"]
    assert mock["missing_confirmations"] == api["missing_confirmations"]


def test_provider_exception_is_redacted_before_deterministic_fallback() -> None:
    secret = "fixture-key-never-sent"
    config = SimpleNamespace(
        adapter="openai_compatible",
        provider_id="fixture-provider",
        model="test-model",
        configuration_source="generic_env",
        stream=False,
        max_retries=0,
        api_key_value=lambda: secret,
    )
    failing_client = SimpleNamespace(
        chat=lambda *_args, **_kwargs: (
            (_ for _ in ()).throw(
                RuntimeError(
                    f"api_key={secret} at https://fixture.invalid/v1?token={secret}"
                )
            )
        )
    )
    with patch(
        "fire_agent_demo.runtime.stages.decision.agent_brain.llm_adapter.load_chat_model_config",
        return_value=config,
    ), patch(
        "fire_agent_demo.runtime.stages.decision.agent_brain.llm_adapter.create_chat_model_client",
        return_value=failing_client,
    ):
        result = run_llm_agent_brain(
            {"structured_incident": {}, "routing_decision": {}},
            baseline_brain=_baseline(),
            runtime_mode="api",
        )
    assert result["fallback_used"] is True
    assert result["llm_status"] == "failed"
    assert secret not in result["llm_error_reason"]
    assert "token=" not in result["llm_error_reason"]
