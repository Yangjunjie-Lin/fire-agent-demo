from __future__ import annotations

from fire_agent_demo.evaluation.fireagent_bench.methods.causal_ablations import (
    causal_result_metadata,
)
from fire_agent_demo.evaluation.module_tracks import TRACK_REGISTRY, get_track


EXPECTED_TRACKS = {
    "semantic_adapter",
    "safe_router",
    "rule_evidence_layer",
    "knowledge_evidence_layer",
    "dynamic_state_layer",
    "risk_assessment",
    "agent_brain",
    "safety_checker",
    "hitl",
    "composer_final_gate",
    "end_to_end",
}


def test_module_track_registry_contains_expected_tracks():
    assert set(TRACK_REGISTRY) == EXPECTED_TRACKS


def test_track_specs_have_required_sections():
    for module_id in EXPECTED_TRACKS:
        track = get_track(module_id)
        assert track.problem
        assert track.applicable_cases
        assert track.gold_source
        assert track.inputs
        assert track.outputs
        assert track.functional_metrics
        assert track.safety_metrics
        assert track.efficiency_metrics
        assert track.downstream_contribution
        assert track.failure_modes
        assert track.limitations


def test_knowledge_track_is_lightweight_graphrag_style_not_full_graphrag():
    track = get_track("knowledge_evidence_layer")
    text = " ".join(
        [
            track.problem,
            track.downstream_contribution,
            *track.limitations,
        ]
    ).lower()
    assert "lightweight" in text
    assert "graphrag-style" in text
    assert "not full graphrag" in text


def test_risk_track_separates_severity_from_confidence():
    track = get_track("risk_assessment")
    text = " ".join([track.problem, *track.outputs, *track.functional_metrics]).lower()
    assert "severity" in text
    assert "confidence" in text


def test_semantic_adapter_causal_ablation_is_not_supported_until_cleanly_disabled():
    meta = causal_result_metadata("causal_no_semantic_adapter")
    assert meta["method_status"] == "not_supported_by_current_pipeline"
    assert meta["causal_claim"] is False
    assert meta["disabled_module"] == "semantic_adapter"
    assert any("call_count=0" in item for item in meta["known_limitations"])
