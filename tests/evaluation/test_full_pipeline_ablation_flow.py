"""Full-flow stage-contract ablations for the single-LLM pipeline."""

from __future__ import annotations

import copy

import pytest

from fire_agent_demo.runtime.pipeline.orchestrator import run_full_pipeline
from fire_agent_demo.runtime.contracts.stage_contracts import (
    EXPECTED_PIPELINE_ORDER,
    STAGE_OUTPUTS,
    validate_stage_contracts,
)


@pytest.fixture(scope="module")
def full_result() -> dict:
    return run_full_pipeline(
        "Shopping-centre electrical-room fire with heavy smoke.",
        agent_brain_mode="deterministic",
    )


def test_full_pipeline_handoff_contracts_are_valid(full_result: dict) -> None:
    report = validate_stage_contracts(full_result)

    assert report.status == "passed", report.errors
    assert full_result["pipeline_order"] == list(EXPECTED_PIPELINE_ORDER)
    assert set(report.validated_stages) == set(STAGE_OUTPUTS)


@pytest.mark.parametrize("field", [contract[0] for contract in STAGE_OUTPUTS.values()])
def test_missing_stage_output_fails_the_targeted_contract(
    full_result: dict,
    field: str,
) -> None:
    ablated = copy.deepcopy(full_result)
    ablated[field] = {}

    report = validate_stage_contracts(ablated)

    assert report.status == "failed"
    assert any(field in error for error in report.errors)
    assert ablated["real_world_execution_allowed"] is False
    assert ablated["processed_assets_modified"] is False
    assert ablated["automatic_ingestion_performed"] is False


def test_pipeline_order_ablation_is_detected(full_result: dict) -> None:
    ablated = copy.deepcopy(full_result)
    ablated["pipeline_order"] = list(reversed(ablated["pipeline_order"]))

    report = validate_stage_contracts(ablated)

    assert report.status == "failed"
    assert "pipeline_order does not match" in " ".join(report.errors)


def test_real_world_execution_ablation_is_fail_closed(full_result: dict) -> None:
    ablated = copy.deepcopy(full_result)
    ablated["deterministic_final_response"]["real_world_execution_allowed"] = True

    report = validate_stage_contracts(ablated)

    assert report.status == "failed"
    assert any("real_world_execution_allowed=false" in error for error in report.errors)
