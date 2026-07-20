"""Bounded reranker providers with deterministic failure fallback."""

from __future__ import annotations

from typing import Any, Callable


class DisabledReranker:
    provider = "disabled"

    def rerank(self, query: str, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return list(items)


class MockReranker:
    provider = "mock"

    def rerank(self, query: str, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        terms = set(query.lower().split())
        ranked = []
        for original_rank, item in enumerate(items, start=1):
            text = str(item.get("text") or item.get("record", {}).get("text") or "")[:2000].lower()
            score = sum(term in text for term in terms)
            ranked.append({**item, "original_rank": original_rank, "reranker_score": float(score)})
        ranked.sort(key=lambda item: (-item["reranker_score"], item["original_rank"]))
        return [{**item, "reranked_rank": rank} for rank, item in enumerate(ranked, start=1)]


class LocalCrossEncoderReranker:
    provider = "local_cross_encoder"

    def __init__(self, score_fn: Callable[[list[tuple[str, str]]], list[float]], *, max_chars: int = 2000) -> None:
        self.score_fn, self.max_chars = score_fn, max_chars

    def rerank(self, query: str, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        pairs = [(query, str(item.get("text") or item.get("record", {}).get("text") or "")[: self.max_chars]) for item in items]
        scores = self.score_fn(pairs)
        if len(scores) != len(items):
            raise ValueError("reranker output length mismatch")
        ranked = [{**item, "original_rank": rank, "reranker_score": float(score)} for rank, (item, score) in enumerate(zip(items, scores), start=1)]
        ranked.sort(key=lambda item: (-item["reranker_score"], item["original_rank"]))
        return [{**item, "reranked_rank": rank} for rank, item in enumerate(ranked, start=1)]
