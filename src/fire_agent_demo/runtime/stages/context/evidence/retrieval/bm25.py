"""Dependency-free Chinese/English BM25 with deterministic fingerprints."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter
from typing import Any, Callable


def bilingual_tokenize(text: str) -> list[str]:
    lowered = text.lower()
    tokens = re.findall(r"[a-z][a-z0-9_]+", lowered)
    for segment in re.findall(r"[\u4e00-\u9fff]+", lowered):
        tokens.extend(segment)
        tokens.extend(segment[index : index + 2] for index in range(len(segment) - 1))
    return tokens


class BM25Index:
    def __init__(
        self,
        records: list[dict[str, Any]],
        *,
        text_getter: Callable[[dict[str, Any]], str] | None = None,
        id_getter: Callable[[dict[str, Any]], str] | None = None,
        tokenizer: Callable[[str], list[str]] = bilingual_tokenize,
        k1: float = 1.5,
        b: float = 0.75,
    ) -> None:
        self.records = list(records)
        self.text_getter = text_getter or (lambda item: str(item.get("text") or item.get("content") or ""))
        self.id_getter = id_getter or (lambda item: str(item.get("chunk_id") or item.get("id") or ""))
        self.tokenizer = tokenizer
        self.k1, self.b = float(k1), float(b)
        self.term_frequencies = [Counter(tokenizer(self.text_getter(item))) for item in self.records]
        self.document_lengths = [sum(counter.values()) for counter in self.term_frequencies]
        self.average_length = sum(self.document_lengths) / len(self.document_lengths) if self.document_lengths else 0.0
        document_frequency: Counter[str] = Counter()
        for counter in self.term_frequencies:
            document_frequency.update(counter.keys())
        self.document_frequency = document_frequency
        identity = [
            [self.id_getter(record), hashlib.sha256(self.text_getter(record).encode("utf-8")).hexdigest()]
            for record in self.records
        ]
        self.fingerprint = hashlib.sha256(
            json.dumps({"identity": identity, "k1": self.k1, "b": self.b}, sort_keys=True).encode("utf-8")
        ).hexdigest()

    def _idf(self, term: str) -> float:
        count = self.document_frequency.get(term, 0)
        total = len(self.records)
        return math.log(1 + (total - count + 0.5) / (count + 0.5)) if total else 0.0

    def search(
        self,
        query: str,
        *,
        top_k: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        query_terms = self.tokenizer(query)
        filters = filters or {}
        results: list[dict[str, Any]] = []
        for index, record in enumerate(self.records):
            if any(record.get(key) not in (value if isinstance(value, list) else [value]) for key, value in filters.items()):
                continue
            length = self.document_lengths[index]
            denominator_scale = 1 - self.b + self.b * length / self.average_length if self.average_length else 1.0
            score = 0.0
            for term in query_terms:
                frequency = self.term_frequencies[index].get(term, 0)
                if frequency:
                    score += self._idf(term) * frequency * (self.k1 + 1) / (frequency + self.k1 * denominator_scale)
            if score > 0:
                results.append({"id": self.id_getter(record), "score": round(score, 8), "record": record, "backend": "bm25"})
        results.sort(key=lambda item: (-item["score"], item["id"]))
        return results[:top_k]
