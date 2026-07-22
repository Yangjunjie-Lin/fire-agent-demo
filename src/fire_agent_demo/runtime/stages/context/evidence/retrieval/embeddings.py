"""Embedding provider boundary; no paid provider is required by tests."""

from __future__ import annotations

import hashlib
import math
from typing import Callable, Protocol

from fire_agent_demo.shared.offline_guard import assert_offline_transport_allowed


class EmbeddingProvider(Protocol):
    provider: str
    model_name: str
    version: str
    dimension: int

    def embed(self, texts: list[str]) -> list[list[float]]: ...

    def manifest(self) -> dict[str, object]: ...


class DisabledEmbeddingProvider:
    provider, model_name, version, dimension = "disabled", "none", "1", 0

    def embed(self, texts: list[str]) -> list[list[float]]:
        raise RuntimeError("dense retrieval disabled")

    def manifest(self) -> dict[str, object]:
        return {"provider": self.provider, "model_name": self.model_name, "version": self.version, "dimension": 0, "model_hash": None}


class MockEmbeddingProvider:
    """Deterministic test provider; explicitly labeled mock, never formal."""

    provider, model_name, version = "mock", "sha256-byte-vector", "1"

    def __init__(self, dimension: int = 32, *, seed: int = 0) -> None:
        self.dimension = dimension
        self.seed = int(seed)

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = []
        for text in texts:
            raw = hashlib.sha256(f"{self.seed}|{text}".encode("utf-8")).digest()
            vector = [((raw[index % len(raw)] / 255.0) * 2 - 1) for index in range(self.dimension)]
            norm = math.sqrt(sum(value * value for value in vector)) or 1.0
            vectors.append([value / norm for value in vector])
        return vectors

    def manifest(self) -> dict[str, object]:
        return {"provider": self.provider, "model_name": self.model_name, "version": self.version, "dimension": self.dimension, "seed": self.seed, "model_hash": hashlib.sha256(f"{self.model_name}:{self.version}:{self.dimension}:{self.seed}".encode()).hexdigest()}


class LocalEmbeddingProvider:
    provider = "local"

    def __init__(self, embed_fn: Callable[[list[str]], list[list[float]]], *, model_name: str, version: str, model_hash: str, dimension: int) -> None:
        self.embed_fn, self.model_name, self.version = embed_fn, model_name, version
        self.model_hash, self.dimension = model_hash, dimension

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = self.embed_fn(texts)
        if any(len(vector) != self.dimension for vector in vectors):
            raise ValueError("local embedding dimension mismatch")
        return vectors

    def manifest(self) -> dict[str, object]:
        return {"provider": self.provider, "model_name": self.model_name, "version": self.version, "dimension": self.dimension, "model_hash": self.model_hash}


class APIEmbeddingProvider(LocalEmbeddingProvider):
    provider = "api_optional"

    def embed(self, texts: list[str]) -> list[list[float]]:
        assert_offline_transport_allowed("remote embedding transport")
        return super().embed(texts)


def cosine(left: list[float], right: list[float]) -> float:
    if not left or len(left) != len(right):
        return 0.0
    denominator = math.sqrt(sum(v * v for v in left)) * math.sqrt(sum(v * v for v in right))
    return sum(a * b for a, b in zip(left, right)) / denominator if denominator else 0.0
