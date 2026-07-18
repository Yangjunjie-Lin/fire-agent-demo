from __future__ import annotations

import fire_agent_demo.runtime.stages.decision.escp as escp_module
from fire_agent_demo.shared.config import load_runtime_config
from fire_agent_demo.runtime.pipeline.orchestrator import run_full_pipeline
from fire_agent_demo.runtime.contracts.stage_contracts import validate_escp_stage_contract
from fire_agent_demo.shared.resources import load_resource_bundle


def test_escp_exception_clears_actions_and_fails_closed(
    monkeypatch,
) -> None:
    def fail_escp(**_kwargs):
        raise RuntimeError("intentional contract test failure")

    monkeypatch.setattr(escp_module, "run_escp", fail_escp)
    result = run_full_pipeline(
        "Electrical room fire with heavy smoke and a blocked exit.",
        agent_brain_mode="deterministic",
        resource_bundle=load_resource_bundle(),
        runtime_config=load_runtime_config(),
    )

    assert result["escp_result"]["verification_result"]["plan_valid"] is False
    assert result["escp_result"]["selected_actions"] == []
    assert result["agent_output"]["candidate_actions"] == []
    assert result["safety_result"]["approved_candidate_actions"] == []
    assert result["agent_output"]["requires_human_confirmation"] is True
    assert (
        result["deterministic_final_response"]["final_response_allowed"] is False
    )
    assert validate_escp_stage_contract(result) == ()
