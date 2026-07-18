from __future__ import annotations

from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.providers.mock_judge import (
    MockJudge,
)
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.providers.openai_compatible_judge import (
    OpenAICompatibleJudge,
)
from fire_agent_demo.runtime.contracts.stage_registry import (
    AUTHORITY_CHAIN_V1,
    STAGE_RESPONSIBILITIES_V1,
)


def test_authority_chain_freezes_online_handoffs() -> None:
    assert AUTHORITY_CHAIN_V1 == (
        "input_canonicalizer",
        "incident_parsing",
        "safe_router",
        "selected_module_execution",
        "evidence_registry",
        "risk_assessment",
        "agent_brain",
        "escp",
        "safety_checker",
        "hitl_gate",
        "deterministic_composer",
        "final_gate",
    )
    for left, right in (
        ("agent_brain", "escp"),
        ("escp", "safety_checker"),
        ("safety_checker", "hitl_gate"),
        ("hitl_gate", "deterministic_composer"),
        ("deterministic_composer", "final_gate"),
    ):
        assert AUTHORITY_CHAIN_V1.index(left) + 1 == AUTHORITY_CHAIN_V1.index(right)


def test_external_control_planes_are_not_in_authority_chain() -> None:
    assert "pipeline_supervisor" not in AUTHORITY_CHAIN_V1
    assert "deepeval" not in AUTHORITY_CHAIN_V1
    assert "resource_admin_static_refresh" not in AUTHORITY_CHAIN_V1


def test_stage_responsibilities_freeze_model_action_and_release_authority() -> None:
    assert STAGE_RESPONSIBILITIES_V1["agent_brain"].can_call_llm is True
    assert STAGE_RESPONSIBILITIES_V1["safe_router"].can_call_llm is False
    assert STAGE_RESPONSIBILITIES_V1["deterministic_composer"].can_call_llm is False
    assert STAGE_RESPONSIBILITIES_V1["safety_checker"].can_approve_actions is True
    assert STAGE_RESPONSIBILITIES_V1["final_gate"].can_release_output is True
    assert all(
        responsibility.can_create_actions is False
        for responsibility in STAGE_RESPONSIBILITIES_V1.values()
    )


def test_deepeval_judges_are_explicitly_external_and_non_authoritative() -> None:
    expected = (
        "external_evaluator",
        "not_online_pipeline_stage",
        "not_action_authority",
    )
    assert MockJudge.authority_markers == expected
    assert OpenAICompatibleJudge.authority_markers == expected
