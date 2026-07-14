from __future__ import annotations

from fire_agent_demo.evaluation.fireagent_bench.validation.asset_validation import (
    validate_evidence_assets,
)
from fire_agent_demo.evaluation.fireagent_bench.execution.prediction_export import (
    export_fireagent_prediction_trace,
)


def test_asset_validation_reports_contract_metrics(raw_pipeline_result):
    prediction = export_fireagent_prediction_trace(
        case_id="FB_ASSET_TEST",
        system_name="full_system",
        run_config={
            "llm_mode": "mock",
            "input_llm_mode": "mock",
            "agent_brain_llm_mode": "mock_api",
            "dynamic_state_backend": "case_snapshot",
            "retrieval_top_k": 5,
        },
        pipeline_result=raw_pipeline_result,
    )
    result = validate_evidence_assets([prediction])
    metrics = result["metrics"]
    assert metrics["rule_id_validity_rate"] == 1.0
    assert metrics["evidence_id_validity_rate"] == 1.0
    assert metrics["citation_existence_rate"] == 1.0
    assert metrics["taxonomy_consistency_rate"] == 1.0
    assert metrics["dynamic_state_freshness_coverage"] == 0.0
