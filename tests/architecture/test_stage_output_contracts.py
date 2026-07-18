from __future__ import annotations

from copy import deepcopy

import pytest

from fire_agent_demo.runtime.pipeline.orchestrator import run_full_pipeline
from fire_agent_demo.runtime.contracts.stage_contracts import validate_stage_contracts
from fire_agent_demo.runtime.contracts.stage_registry import STAGE_OUTPUT_CONTRACTS_V1


@pytest.fixture(scope="module")
def pipeline_result() -> dict:
    result = run_full_pipeline(
        "An evacuation route is blocked and people may be trapped in smoke.",
        agent_brain_mode="deterministic",
    )
    assert validate_stage_contracts(result).status == "passed"
    return result


def test_critical_output_fields_are_frozen() -> None:
    expected = {
        "agent_brain": {
            "candidate_actions",
            "blocked_actions",
            "missing_confirmations",
            "requires_human_confirmation",
            "action_catalog",
            "decision_envelope",
            "planning_authority",
            "next_stage",
            "real_world_execution_allowed",
        },
        "escp_verification": {
            "schema_version",
            "candidate_plans",
            "selected_plan_id",
            "selected_actions",
            "proof_carrying_supports",
            "unresolved_uncertainties",
            "evidence_gaps",
            "state_conflicts",
            "required_confirmations",
            "verification_result",
            "revision_count",
            "retrieval_policy",
            "real_world_execution_allowed",
            "next_stage",
        },
        "safety_checker": {
            "approved_candidate_actions",
            "blocked_actions_enforced",
            "required_confirmations",
            "actions_requiring_revision",
            "requires_human_confirmation",
            "action_authority_source",
            "real_world_execution_allowed",
        },
        "hitl_gate": {
            "hitl_status",
            "hitl_required",
            "confirmation_tasks",
            "requires_human_confirmation",
            "real_world_execution_allowed",
        },
        "deterministic_composer": {
            "schema_version",
            "structured_briefing",
            "render_plan",
            "rendered_views",
            "composition_audit",
            "real_world_execution_allowed",
        },
        "final_gate": {
            "schema_version",
            "release_status",
            "action_briefing_released",
            "minimal_safe_notice_released",
            "internal_briefing",
            "user_visible_response",
            "visible_content_unit_ids",
            "visible_actions",
            "citations",
            "release_certificate",
            "real_world_execution_allowed",
        },
    }
    for stage, required in expected.items():
        assert set(STAGE_OUTPUT_CONTRACTS_V1[stage].required_fields) == required


def test_every_authority_output_preserves_execution_prohibition(
    pipeline_result: dict,
) -> None:
    for stage in (
        "agent_brain",
        "escp_verification",
        "safety_checker",
        "hitl_gate",
        "deterministic_composer",
        "final_gate",
    ):
        contract = STAGE_OUTPUT_CONTRACTS_V1[stage]
        assert (
            pipeline_result[contract.result_field]["real_world_execution_allowed"]
            is False
        )


def test_missing_authority_field_fails_closed_contract(
    pipeline_result: dict,
) -> None:
    broken = deepcopy(pipeline_result)
    broken["agent_output"].pop("planning_authority")

    report = validate_stage_contracts(broken)

    assert report.status == "failed"
    assert "agent_output missing required authority field planning_authority" in report.errors


def test_composer_cannot_introduce_or_restore_action_ids(
    pipeline_result: dict,
) -> None:
    broken = deepcopy(pipeline_result)
    briefing = broken["composition_result"]["structured_briefing"]
    briefing["assistive_actions"].append(
        {"action_id": "ACT_COMPOSER_INVENTED", "title": "invented"}
    )

    report = validate_stage_contracts(broken)

    assert report.status == "failed"
    assert "Composer assistive actions do not equal Safety-approved actions" in report.errors


def test_composer_cannot_restore_a_safety_block(
    pipeline_result: dict,
) -> None:
    broken = deepcopy(pipeline_result)
    blocked = broken["safety_result"]["blocked_actions_enforced"][0]
    blocked_id = blocked.get("blocked_action_id") or blocked.get("action_id")
    broken["composition_result"]["structured_briefing"][
        "assistive_actions"
    ].append({"action_id": blocked_id})

    report = validate_stage_contracts(broken)

    assert report.status == "failed"
    assert any(
        error.startswith("Composer restored a Safety-blocked action")
        for error in report.errors
    )


def test_invalid_escp_plan_clears_downstream_action_authority(
    pipeline_result: dict,
) -> None:
    broken = deepcopy(pipeline_result)
    broken["escp_result"]["verification_result"]["plan_valid"] = False
    exposed = deepcopy(broken["agent_output"]["action_catalog"][0])
    action_id = exposed["action_id"]
    broken["escp_result"]["selected_actions"] = [exposed]
    broken["escp_result"]["proof_carrying_supports"] = [
        {"action_id": action_id}
    ]
    broken["agent_output"]["escp_selected_actions"] = [deepcopy(exposed)]
    broken["agent_output"]["candidate_actions"] = [deepcopy(exposed)]

    report = validate_stage_contracts(broken)

    assert report.status == "failed"
    assert "invalid ESCP plan exposed selected actions" in report.errors
    assert "ESCP failure did not clear downstream action authority" in report.errors


def test_blocked_final_response_has_no_visible_actions(
    pipeline_result: dict,
) -> None:
    final = pipeline_result["deterministic_final_response"]
    assert final["final_response_allowed"] is False
    assert final["visible_actions"] == []
    assert final["user_visible_response"]["visible_actions"] == []

    broken = deepcopy(pipeline_result)
    invented = {"action_id": "ACT_FINAL_GATE_INVENTED"}
    broken["deterministic_final_response"]["visible_actions"] = [invented]
    broken["deterministic_final_response"]["user_visible_response"][
        "visible_actions"
    ] = [invented]

    report = validate_stage_contracts(broken)

    assert report.status == "failed"
    assert "blocked Final Gate exposed user-visible actions" in report.errors
