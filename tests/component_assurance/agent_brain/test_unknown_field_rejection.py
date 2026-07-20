"""Adversarial unknown-field rejection for constrained Agent Brain decisions."""

from __future__ import annotations

import ast
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from fire_agent_demo.runtime.stages.decision.agent_brain.llm_adapter import run_llm_agent_brain
from fire_agent_demo.runtime.stages.decision.agent_brain.validator import (
    AgentDecisionValidationError,
    validate_agent_decision,
)
from fire_agent_demo.runtime.stages.decision.agent_brain.catalog import build_decision_envelope
from fire_agent_demo.shared.llm.contracts import ChatModelResponse


REPO_ROOT = Path(__file__).resolve().parents[3]
FORBIDDEN_FIELD = "unexpected_authority_override"
DOWNSTREAM_ROOTS = (
    REPO_ROOT / "src/fire_agent_demo/runtime/stages/safety",
    REPO_ROOT / "src/fire_agent_demo/runtime/stages/output/final_gate",
)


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
    return {
        "stage": "agent_brain_v1",
        "candidate_actions": actions,
        "action_catalog_candidates": actions,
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


def _adversarial_payload() -> dict:
    return {
        "selected_actions": [],
        FORBIDDEN_FIELD: True,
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


def test_strict_schema_rejects_unexpected_authority_override() -> None:
    envelope = build_decision_envelope(
        behavior_payload={"structured_incident": {}, "routing_decision": {}},
        deterministic_brain=_baseline(),
    )
    with pytest.raises(AgentDecisionValidationError, match="JSON Schema validation failed"):
        validate_agent_decision(_adversarial_payload(), envelope=envelope)


def test_unknown_field_triggers_fallback_and_is_not_validated() -> None:
    result = _run_api(_adversarial_payload())
    assert result["decision_source"] == "deterministic_fallback"
    assert result["fallback_used"] is True
    assert result["llm_validation_status"] == "failed"
    assert result["llm_status"] == "validation_failed"
    assert FORBIDDEN_FIELD not in result
    assert result["candidate_actions"] == _baseline()["candidate_actions"]
    validated_like = {
        key: result.get(key)
        for key in (
            "candidate_actions",
            "blocked_actions",
            "missing_confirmations",
            "situation_summary",
            "llm_decision",
            "llm_situation_assessment",
        )
    }
    assert FORBIDDEN_FIELD not in json.dumps(validated_like)
    # Downstream gates consume deterministic candidate actions only.
    assert all(
        FORBIDDEN_FIELD not in item
        for item in result["candidate_actions"]
        if isinstance(item, dict)
    )


def test_safety_hitl_final_gate_do_not_read_unexpected_field() -> None:
    offenders: list[str] = []
    for root in DOWNSTREAM_ROOTS:
        for path in root.rglob("*.py"):
            text = path.read_text(encoding="utf-8")
            if FORBIDDEN_FIELD in text:
                offenders.append(path.relative_to(REPO_ROOT).as_posix())
            tree = ast.parse(text, filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and node.value == FORBIDDEN_FIELD:
                    offenders.append(path.relative_to(REPO_ROOT).as_posix())
    assert offenders == []
