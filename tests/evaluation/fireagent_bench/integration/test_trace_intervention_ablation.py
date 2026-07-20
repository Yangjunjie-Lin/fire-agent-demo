from __future__ import annotations

from fire_agent_demo.control_planes.evaluation.fireagent_bench.methods.ablations import apply_ablation


def test_no_4b_removes_evidence_supports_and_citations(raw_pipeline_result):
    ablated = apply_ablation(raw_pipeline_result, "no_4b")
    assert ablated["evidence_results"] == []
    assert ablated["evidence_bundles"] == []
    assert ablated["citation_audit"] == {}
    assert ablated["agent_output"]["candidate_actions"][0]["supporting_evidence_chunk_ids"] == []
    assert ablated["deterministic_final_response"]["citations"] == []


def test_no_4c_removes_state_supports_and_marks_gap(raw_pipeline_result):
    raw_pipeline_result["agent_output"]["candidate_actions"][0]["supporting_state_ids"] = ["STATE_1"]
    ablated = apply_ablation(raw_pipeline_result, "no_4c")
    assert ablated["dynamic_state_results"] == {}
    assert ablated["agent_output"]["candidate_actions"][0]["supporting_state_ids"] == []
    assert any(
        item.get("description") == "dynamic_state_gap"
        for item in ablated["fireagent_bench_intervention_gaps"]
    )
