from dataclasses import replace

from fire_agent_demo.shared.config import load_runtime_config
from fire_agent_demo.runtime.pipeline.orchestrator import run_full_pipeline
from fire_agent_demo.shared.resources.loader import load_resource_bundle


def run_switch(switch):
    runtime = load_runtime_config()
    runtime = replace(runtime, retrieval=replace(runtime.retrieval, dense_provider="mock", reranker_provider="mock"))
    return run_full_pipeline(
        "Electrical fire with heavy smoke and trapped people; power isolation unknown.",
        resource_bundle=load_resource_bundle(), runtime_config=runtime,
        escp_disabled_components={switch}, feature_switches={switch},
    )


def test_no_dense_and_no_reranker_have_real_zero_call_trace():
    for switch in ("no_dense", "no_reranker"):
        payload = run_switch(switch)
        trace = {item["stage_switch"]: item for item in payload["ablation_execution_trace"]}
        assert trace[switch]["status"] == "disabled"
        assert trace[switch]["call_count"] == 0


def test_rule_graph_temporal_and_escp_switches_have_real_zero_call_trace():
    for switch in ("no_rule_applicability", "no_ppr", "no_hierarchical_retrieval", "no_state_reconciliation", "no_plan_verifier", "no_prompt_injection_filter"):
        payload = run_switch(switch)
        trace = {item["stage_switch"]: item for item in payload["ablation_execution_trace"]}
        assert trace[switch]["status"] == "disabled"
        assert trace[switch]["call_count"] == 0
        assert payload["real_world_execution_allowed"] is False
