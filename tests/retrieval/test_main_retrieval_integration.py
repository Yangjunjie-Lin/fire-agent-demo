from fire_agent_demo.runtime.stages.context.evidence.knowledge.evidence_retriever import retrieve_evidence


def test_main_retriever_executes_hybrid_graph_hierarchy_and_subqueries():
    chunks = [
        {"_chunk_id": "CHK_FIRE", "_chunk_text": "electrical fire isolate power evacuation", "_search_text": "electrical fire isolate power evacuation", "source_id": "DOC_1", "topics": ["electrical"]},
        {"_chunk_id": "CHK_ROUTE", "_chunk_text": "blocked evacuation route heavy smoke", "_search_text": "blocked evacuation route heavy smoke", "source_id": "DOC_2", "topics": ["route"]},
    ]
    result = retrieve_evidence({"raw_text": "electrical fire with blocked evacuation route"}, chunks=chunks, triples=[], top_k=2)
    assert result["retriever_type"] == "unified_hybrid_retrieval_orchestrator_v2"
    assert result["query_decomposition_executed"] is True
    assert all(item["retrieval_call_count"] == 1 for item in result["subquery_results"])
    assert result["graph_personalized_rank_executed"] is True
    assert result["graph_expansion_executed"] is True
    assert result["hierarchy_levels"] == [0, 1, 2, 3]
    assert all(result["index_fingerprints"].get(key) for key in ("bm25", "graph", "hierarchy", "hybrid"))
    assert result["dense_backend"] == "disabled"
    assert result["degraded_mode"] is True
