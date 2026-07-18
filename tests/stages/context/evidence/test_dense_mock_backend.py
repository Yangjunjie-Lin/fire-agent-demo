from fire_agent_demo.runtime.stages.context.evidence.retrieval.embeddings import MockEmbeddingProvider, cosine
from fire_agent_demo.runtime.stages.context.evidence.retrieval.hybrid import HybridRetriever


def test_mock_dense_is_stable_distinct_and_really_used():
    provider = MockEmbeddingProvider(seed=11)
    vectors = provider.embed(["power isolation", "evacuation route", "power isolation"])
    assert vectors[0] == vectors[2]
    assert cosine(vectors[0], vectors[1]) != cosine(vectors[0], vectors[2])
    result = HybridRetriever([
        {"chunk_id": "P", "text": "power isolation"}, {"chunk_id": "R", "text": "evacuation route"},
    ], embedding_provider=provider).retrieve("power", top_k=2)
    assert result["dense_manifest"]["provider"] == "mock"
    assert any(item["dense_score"] != 0 for item in result["matches"])
    assert result["index_fingerprint"]
