from __future__ import annotations

import time

from fire_agent_demo.shared.config import load_runtime_config
from fire_agent_demo.runtime.contracts.invariants import record_llm_call
from fire_agent_demo.runtime.pipeline import PipelineSupervisor, ScenarioRequest
from fire_agent_demo.shared.resources import load_resource_bundle


def _request(**overrides):
    values = {
        "scenario": "Smoke reported in an electrical room.",
        "agent_brain_mode": "deterministic",
        "resource_bundle": load_resource_bundle(),
        "runtime_config": load_runtime_config(),
    }
    values.update(overrides)
    return ScenarioRequest(**values)


def test_stage_status_is_populated_for_every_canonical_stage() -> None:
    result = PipelineSupervisor().run(_request())
    status = result["supervisor_record"]["stage_status"]
    assert {
        "input_canonicalizer",
        "incident_parsing",
        "safe_router",
        "selected_module_execution",
        "risk_assessment",
        "agent_brain",
        "safety_checker",
        "hitl_gate",
        "deterministic_composer",
        "final_gate",
    }.issubset(status)
    assert result["stage_contract_status"] == "passed"


def test_contract_failure_returns_failed_closed() -> None:
    result = PipelineSupervisor(pipeline_callable=lambda _scenario: {}).run(_request())
    assert result["supervisor_status"] == "failed_closed"
    assert result["stage_contract_status"] == "failed"
    assert result["deterministic_final_response"]["final_response_allowed"] is False


def test_boundary_violation_is_reported_as_violated_on_failed_closed_result() -> None:
    def violating_pipeline(_scenario: str, **_kwargs):
        record_llm_call(
            caller="composer",
            mode="llm_api",
            adapter="openai_compatible",
            provider_id="custom",
            model="test-model",
        )
        return {}

    result = PipelineSupervisor(pipeline_callable=violating_pipeline).run(_request())
    assert result["supervisor_status"] == "failed_closed"
    assert result["llm_boundary_status"] == "violated"
    assert result["llm_boundary_violations"] == ["composer"]


def test_overall_timeout_sets_cooperative_cancellation() -> None:
    def cooperative_pipeline(_scenario: str, *, cancellation_token, **_kwargs):
        while not cancellation_token.is_cancelled:
            time.sleep(0.002)
        cancellation_token.raise_if_cancelled()
        return {}

    result = PipelineSupervisor(pipeline_callable=cooperative_pipeline).run(
        _request(timeout_seconds=0.02)
    )
    assert result["supervisor_status"] == "failed_closed"
    assert result["supervisor_error_type"] == "TimeoutError"
    assert result["supervisor_record"]["cancellation_requested"] is True
    assert result["supervisor_record"]["timeout_semantics"] == (
        "cooperative_cancellation_with_grace_period"
    )


def test_missing_resource_or_unsafe_config_fails_closed() -> None:
    missing = PipelineSupervisor().run(_request(resource_bundle=None))
    assert missing["supervisor_status"] == "failed_closed"
    assert missing["real_world_execution_allowed"] is False
