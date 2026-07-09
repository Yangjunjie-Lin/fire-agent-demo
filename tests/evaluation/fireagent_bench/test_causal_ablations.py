from __future__ import annotations

from fire_agent_demo.evaluation.fireagent_bench.causal_ablations import (
    CAUSAL_METHOD_IDS,
    causal_result_metadata,
    is_causal_method,
)
from fire_agent_demo.evaluation.fireagent_bench.runner import SUPPORTED_METHODS


def test_causal_methods_are_registered_separately_from_trace_intervention():
    assert "causal_no_knowledge_evidence_layer" in SUPPORTED_METHODS
    assert "no_4b" in SUPPORTED_METHODS
    assert is_causal_method("causal_no_4b") is False


def test_supported_causal_metadata_claims_reexecution():
    meta = causal_result_metadata("causal_no_knowledge_evidence_layer")
    assert meta["ablation_protocol"] == "reexecuted_causal_ablation_v1"
    assert meta["causal_claim"] is True
    assert meta["reexecution"] is True
    assert meta["method_status"] == "completed"


def test_all_causal_methods_have_metadata():
    for method in CAUSAL_METHOD_IDS:
        meta = causal_result_metadata(method)
        assert "disabled_module" in meta
