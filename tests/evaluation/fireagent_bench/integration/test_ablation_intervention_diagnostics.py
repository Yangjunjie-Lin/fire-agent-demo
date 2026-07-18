from __future__ import annotations

from fire_agent_demo.control_planes.evaluation.fireagent_bench.methods.ablations import apply_ablation


def test_no_4b_has_intervention_diagnostics(raw_pipeline_result):
    out = apply_ablation(raw_pipeline_result, "no_4b")
    diag = out["fireagent_bench_intervention_diagnostics"]
    assert "removed_evidence_support_count" in diag
    assert "affected_case_count" in diag


def test_no_4c_has_intervention_diagnostics(raw_pipeline_result):
    out = apply_ablation(raw_pipeline_result, "no_4c")
    diag = out["fireagent_bench_intervention_diagnostics"]
    assert "added_missing_confirmations_count" in diag
    assert "changed_degraded_status_count" in diag
