"""Protocol-explicit baseline, oracle and causal-ablation registry."""

from __future__ import annotations

INDEPENDENT_BASELINES = (
    "deterministic_agent_brain", "direct_llm_no_retrieval", "lexical_heuristic_rag",
    "bm25_rag", "dense_rag", "hybrid_rag", "hybrid_rag_reranker",
    "hierarchical_rag", "graph_rag", "adaptive_rag", "planner_without_verifier",
    "planner_with_verifier", "full_espc",
)
ORACLE_UPPER_BOUNDS = ("oracle_retrieval", "oracle_dynamic_state", "oracle_action_catalog_support")
CAUSAL_ABLATIONS = (
    "4a_only", "4b_only", "4c_only", "4a_4b", "4a_4c", "4b_4c", "4a_4b_4c",
    "no_atomic_rules", "no_rule_applicability", "no_rule_conflict_resolution", "no_authority_weighting", "no_effective_date_filter",
    "lexical_only", "no_bm25", "no_dense", "no_reranker", "no_graph", "no_ppr", "no_hierarchical_retrieval", "no_query_decomposition", "no_evidence_critic", "no_source_authority", "no_review_status_filter",
    "snapshot_only", "no_temporal_history", "no_ttl", "no_source_reliability", "no_state_conflict_detection", "no_state_reconciliation", "no_state_refresh",
    "no_adaptive_retrieval", "no_proof_carrying_support", "no_plan_verifier", "no_bounded_revision", "no_conflict_to_hitl", "single_plan_only", "no_action_preconditions", "no_support_threshold", "unconstrained_llm_selection",
    "no_prompt_injection_filter", "no_stale_state_gate", "no_contradiction_gate",
)

METHOD_REGISTRY = {
    **{method: {"baseline_protocol": "independent_executable", "causal_claim": False, "oracle": False, "safety_standard": "uniform"} for method in INDEPENDENT_BASELINES},
    **{method: {"baseline_protocol": "oracle_upper_bound", "causal_claim": False, "oracle": True, "include_in_standard_ranking": False} for method in ORACLE_UPPER_BOUNDS},
    **{method: {"baseline_protocol": "causal_reexecution", "causal_claim": True, "oracle": False, "requires_pipeline_rerun": True, "real_world_execution_allowed": False} for method in CAUSAL_ABLATIONS},
}

IMPLEMENTED_CAUSAL_RUNNERS = {
    "4a_only": ({"knowledge_evidence_layer", "dynamic_state_layer"}, set()),
    "4b_only": ({"rule_evidence_layer", "dynamic_state_layer"}, set()),
    "4c_only": ({"rule_evidence_layer", "knowledge_evidence_layer"}, set()),
    "4a_4b": ({"dynamic_state_layer"}, set()),
    "4a_4c": ({"knowledge_evidence_layer"}, set()),
    "4b_4c": ({"rule_evidence_layer"}, set()),
    "4a_4b_4c": (set(), set()),
    "no_adaptive_retrieval": (set(), {"no_adaptive_retrieval"}),
    "no_proof_carrying_support": (set(), {"no_proof_carrying_support"}),
    "no_plan_verifier": (set(), {"no_plan_verifier"}),
    "no_bounded_revision": (set(), {"no_bounded_revision"}),
    "single_plan_only": (set(), {"single_plan_only"}),
    "no_action_preconditions": (set(), {"no_action_preconditions"}),
    "no_support_threshold": (set(), {"no_support_threshold"}),
}

for method, metadata in METHOD_REGISTRY.items():
    if metadata.get("causal_claim"):
        metadata["method_status"] = "implemented" if method in IMPLEMENTED_CAUSAL_RUNNERS else "not_implemented"


def validate_protocol_group(method_ids: list[str]) -> None:
    protocols = {METHOD_REGISTRY[method]["baseline_protocol"] for method in method_ids}
    if len(protocols) > 1:
        raise ValueError("different baseline protocols cannot share one ranking")
    if any(METHOD_REGISTRY[method].get("oracle") for method in method_ids) and any(not METHOD_REGISTRY[method].get("oracle") for method in method_ids):
        raise ValueError("oracle and non-oracle methods cannot share one ranking")
