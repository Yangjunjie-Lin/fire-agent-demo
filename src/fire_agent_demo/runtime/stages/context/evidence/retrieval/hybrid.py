"""Configurable sparse/dense fusion with explicit degraded-mode traces."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from fire_agent_demo.runtime.stages.context.evidence.retrieval.bm25 import BM25Index
from fire_agent_demo.runtime.stages.context.evidence.retrieval.embeddings import DisabledEmbeddingProvider, cosine
from fire_agent_demo.runtime.stages.context.evidence.retrieval.reranker import DisabledReranker


class HybridRetriever:
    def __init__(self, records: list[dict[str, Any]], *, embedding_provider: Any | None = None, reranker: Any | None = None, fusion: str = "weighted", sparse_weight: float = 1.0, dense_weight: float = 1.0) -> None:
        self.records = list(records)
        self.embedding_provider = embedding_provider or DisabledEmbeddingProvider()
        self.reranker = reranker or DisabledReranker()
        self.fusion = fusion
        self.sparse_weight, self.dense_weight = sparse_weight, dense_weight
        self.bm25 = BM25Index(self.records, text_getter=self._text, id_getter=self._id)
        self._dense_vectors: list[list[float]] | None = None
        self.index_fingerprint = hashlib.sha256(json.dumps({"bm25": self.bm25.fingerprint, "embedding": self.embedding_provider.manifest()}, sort_keys=True).encode()).hexdigest()

    @staticmethod
    def _id(item: dict[str, Any]) -> str:
        return str(item.get("chunk_id") or item.get("_chunk_id") or item.get("id") or "")

    @staticmethod
    def _text(item: dict[str, Any]) -> str:
        return str(item.get("text") or item.get("_chunk_text") or item.get("content") or "")

    def retrieve(self, query: str, *, top_k: int = 10, filters: dict[str, Any] | None = None) -> dict[str, Any]:
        sparse = self.bm25.search(query, top_k=max(top_k * 3, top_k), filters=filters)
        sparse_scores = {item["id"]: item["score"] for item in sparse}
        dense_scores: dict[str, float] = {}
        degraded = False
        degradation_reason = None
        try:
            if self.embedding_provider.provider != "disabled":
                if self._dense_vectors is None:
                    self._dense_vectors = self.embedding_provider.embed([self._text(item) for item in self.records])
                query_vector = self.embedding_provider.embed([query])[0]
                dense_scores = {self._id(record): cosine(query_vector, vector) for record, vector in zip(self.records, self._dense_vectors)}
            else:
                degraded, degradation_reason = True, "dense_backend_disabled"
        except Exception as exc:
            degraded, degradation_reason = True, f"dense_backend_error:{type(exc).__name__}"
            dense_scores = {}

        ranks_sparse = {item["id"]: rank for rank, item in enumerate(sparse, start=1)}
        ranks_dense = {key: rank for rank, (key, _) in enumerate(sorted(dense_scores.items(), key=lambda pair: (-pair[1], pair[0])), start=1)}
        rows = []
        for record in self.records:
            record_id = self._id(record)
            if record_id not in sparse_scores and record_id not in dense_scores:
                continue
            if self.fusion == "rrf":
                score = (1 / (60 + ranks_sparse[record_id]) if record_id in ranks_sparse else 0) + (1 / (60 + ranks_dense[record_id]) if record_id in ranks_dense else 0)
            else:
                score = self.sparse_weight * sparse_scores.get(record_id, 0.0) + self.dense_weight * dense_scores.get(record_id, 0.0)
            rows.append({"id": record_id, "chunk_id": record_id, "text": self._text(record), "record": record, "score": round(score, 8), "sparse_score": sparse_scores.get(record_id, 0.0), "dense_score": dense_scores.get(record_id, 0.0)})
        rows.sort(key=lambda item: (-item["score"], item["id"]))
        before_rerank = rows[: max(top_k * 2, top_k)]
        reranker_fallback = False
        try:
            ranked = self.reranker.rerank(query, before_rerank)
        except Exception:
            ranked, reranker_fallback = before_rerank, True
        return {"schema_version": "hybrid-retrieval-v2", "matches": ranked[:top_k], "sparse_backend": "bm25", "dense_manifest": self.embedding_provider.manifest(), "reranker_provider": self.reranker.provider, "fusion": self.fusion, "degraded_mode": degraded, "degradation_reason": degradation_reason, "reranker_fallback": reranker_fallback, "index_fingerprint": self.index_fingerprint, "retrieval_call_count": 1}
