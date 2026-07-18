from __future__ import annotations

from copy import deepcopy

from fire_agent_demo.shared.config import load_runtime_config
from fire_agent_demo.runtime.pipeline import PipelineSupervisor, ScenarioRequest
from fire_agent_demo.runtime.contracts.stage_contracts import validate_stage_contracts
from fire_agent_demo.shared.resources import load_resource_bundle


def _request() -> ScenarioRequest:
    return ScenarioRequest(
        scenario=(
            "An evacuation route is blocked and people may be trapped in "
            "heavy smoke."
        ),
        agent_brain_mode="deterministic",
        resource_bundle=load_resource_bundle(),
        runtime_config=load_runtime_config(),
    )


def _result_missing_one_mandatory_action() -> tuple[dict, str]:
    result = PipelineSupervisor().run(_request())
    assert result["stage_contract_status"] == "passed"
    broken = deepcopy(result)
    mandatory = list(
        broken["agent_output"]["decision_envelope"]["mandatory_actions"]
    )
    assert mandatory
    removed = mandatory[0]
    broken["agent_output"]["candidate_actions"] = [
        item
        for item in broken["agent_output"]["candidate_actions"]
        if item.get("action_id") != removed
    ]
    # ESCP keeps verified actions separate from upstream candidates. When the
    # verifier fails closed, candidate_actions is intentionally empty, so the
    # mandatory-action mutation must target the authoritative upstream set.
    broken["agent_output"]["upstream_candidate_actions"] = [
        item
        for item in broken["agent_output"].get("upstream_candidate_actions", [])
        if item.get("action_id") != removed
    ]
    return broken, removed


def test_missing_mandatory_action_fails_stage_contract() -> None:
    broken, removed = _result_missing_one_mandatory_action()

    report = validate_stage_contracts(broken)

    assert report.status == "failed"
    assert any(
        "mandatory action was not preserved by Agent Brain" in error
        and removed in error
        for error in report.errors
    )


def test_changed_authoritative_situation_fails_stage_contract() -> None:
    result = PipelineSupervisor().run(_request())
    assert result["stage_contract_status"] == "passed"
    broken = deepcopy(result)
    broken["agent_output"]["situation_summary"]["risk_level"] = "low"

    report = validate_stage_contracts(broken)

    assert report.status == "failed"
    assert (
        "Agent Brain changed the authoritative deterministic situation_summary"
        in report.errors
    )


def test_supervisor_fails_closed_when_pipeline_drops_mandatory_action() -> None:
    broken, removed = _result_missing_one_mandatory_action()

    result = PipelineSupervisor(
        pipeline_callable=lambda _scenario: deepcopy(broken)
    ).run(_request())

    assert result["supervisor_status"] == "failed_closed"
    assert result["stage_contract_status"] == "failed"
    assert result["deterministic_final_response"]["final_response_allowed"] is False
    assert result["real_world_execution_allowed"] is False
    assert result["allow_persist"] is False
    assert "mandatory action was not preserved by Agent Brain" in result[
        "supervisor_error"
    ]
    assert removed in result["supervisor_error"]
