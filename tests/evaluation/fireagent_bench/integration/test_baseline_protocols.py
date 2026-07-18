from __future__ import annotations

from fire_agent_demo.control_planes.evaluation.fireagent_bench.methods.baselines import (
    BASELINE_METHODS,
    baseline_metadata,
)


def test_baseline_metadata_declares_protocol():
    for method in BASELINE_METHODS:
        meta = baseline_metadata(method)
        assert "baseline_protocol" in meta
        assert "independent_reexecution" in meta


def test_trace_intervention_baselines_are_not_independent():
    meta = baseline_metadata("rag_only")
    assert meta["baseline_protocol"] == "diagnostic_trace_intervention_v1"
    assert meta["independent_reexecution"] is False
