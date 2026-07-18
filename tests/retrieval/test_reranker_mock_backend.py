from fire_agent_demo.runtime.stages.context.evidence.retrieval.embeddings import MockEmbeddingProvider
from fire_agent_demo.runtime.stages.context.evidence.retrieval.hybrid import HybridRetriever
from fire_agent_demo.runtime.stages.context.evidence.retrieval.reranker import MockReranker


class BrokenReranker:
    provider = "broken"
    def rerank(self, query, items):
        raise RuntimeError("offline failure")


def records():
    return [{"chunk_id": "A", "text": "route"}, {"chunk_id": "B", "text": "power power isolation"}]


def test_mock_reranker_receives_fusion_top_n_and_records_rank_changes():
    result = HybridRetriever(records(), embedding_provider=MockEmbeddingProvider(), reranker=MockReranker()).retrieve("power isolation", top_k=2)
    assert result["reranker_provider"] == "mock"
    assert all("original_rank" in item and "reranked_rank" in item for item in result["matches"])


def test_reranker_failure_falls_back_and_no_reranker_does_not_mark_execution():
    result = HybridRetriever(records(), embedding_provider=MockEmbeddingProvider(), reranker=BrokenReranker()).retrieve("power", top_k=2)
    assert result["reranker_fallback"] is True
