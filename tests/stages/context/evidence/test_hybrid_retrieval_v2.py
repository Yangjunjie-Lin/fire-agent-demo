from fire_agent_demo.runtime.stages.context.evidence.retrieval import BM25Index, HybridRetriever, critique_evidence, decompose_query
from fire_agent_demo.runtime.stages.context.evidence.retrieval.embeddings import DisabledEmbeddingProvider, MockEmbeddingProvider
from fire_agent_demo.runtime.stages.context.evidence.retrieval.hierarchy import build_hierarchy
from fire_agent_demo.runtime.stages.context.evidence.retrieval.reranker import MockReranker
from fire_agent_demo.runtime.stages.context.evidence.retrieval.typed_graph import TypedEvidenceGraph


RECORDS = [
    {"chunk_id": "CHK_FIRE", "text": "electrical fire isolate power before water", "source_id": "DOC_1", "review_status": "approved"},
    {"chunk_id": "CHK_ROUTE", "text": "疏散通道 route blocked smoke", "source_id": "DOC_2", "review_status": "candidate"},
]


def test_query_decomposition_is_bounded_and_controlled():
    result = decompose_query({"raw_text": "electrical fire with trapped people and blocked route"})
    assert all(item["query_type"] in {"applicable_rules", "hazard_mechanism", "evacuation_route", "trapped_people", "equipment_state", "suppression_constraints", "historical_case", "missing_dynamic_state", "contradiction_check"} for item in result["subqueries"])
    assert len(result["subqueries"]) <= 9


def test_bm25_filter_and_fingerprint_are_deterministic():
    one = BM25Index(RECORDS)
    two = BM25Index(RECORDS)
    assert one.fingerprint == two.fingerprint
    result = one.search("fire power", filters={"review_status": "approved"})
    assert [item["id"] for item in result] == ["CHK_FIRE"]


def test_disabled_dense_is_explicit_degraded_mode():
    result = HybridRetriever(RECORDS, embedding_provider=DisabledEmbeddingProvider()).retrieve("fire")
    assert result["degraded_mode"] is True
    assert result["degradation_reason"] == "dense_backend_disabled"


def test_mock_dense_and_reranker_use_same_contract():
    result = HybridRetriever(RECORDS, embedding_provider=MockEmbeddingProvider(), reranker=MockReranker()).retrieve("fire", top_k=1)
    assert result["dense_manifest"]["provider"] == "mock"
    assert result["matches"][0]["reranked_rank"] == 1


def test_typed_graph_paths_are_bounded_and_traceable():
    graph = TypedEvidenceGraph()
    graph.add_node("RULE_1", "Rule")
    graph.add_node("CHK_1", "EvidenceChunk")
    graph.add_node("ACT_1", "Action")
    graph.add_edge("RULE_1", "CHK_1", "supports", supporting_chunk_ids=["CHK_1"])
    graph.add_edge("CHK_1", "ACT_1", "supports", supporting_chunk_ids=["CHK_1"])
    paths = graph.expand(["RULE_1"], max_hops=2)
    assert len(paths) == 2
    assert all(item["graph_path_id"].startswith("PATH_") for item in paths)
    assert graph.personalized_rank(["RULE_1"])["ACT_1"] > 0


def test_hierarchy_never_loses_leaf_lineage():
    nodes = build_hierarchy(RECORDS)
    assert {leaf for node in nodes for leaf in node["leaf_chunk_ids"]} == {"CHK_FIRE", "CHK_ROUTE"}
    assert all(node["new_fact_generation_allowed"] is False for node in nodes)


def test_critic_cannot_approve_actions_or_fabricate_ids():
    result = critique_evidence([{"chunk_id": "CHK_FIRE", "topics": ["power"]}], required_topics=["power"], allowlisted_ids={"CHK_FIRE"})
    assert result["support_level"] == "fully_supported"
    assert result["action_approval_allowed"] is False
