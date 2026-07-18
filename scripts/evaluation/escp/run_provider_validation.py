from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path
from typing import Any

from _bootstrap import ROOT

from fire_agent_demo.runtime.stages.context.evidence.retrieval.embeddings import MockEmbeddingProvider
from fire_agent_demo.runtime.stages.context.evidence.retrieval.hybrid import HybridRetriever
from fire_agent_demo.runtime.stages.context.evidence.retrieval.reranker import MockReranker


RECORDS = [
    {"chunk_id": "POWER", "text": "electrical fire power isolation must be verified"},
    {"chunk_id": "ROUTE", "text": "evacuation route status and alternate exit"},
    {"chunk_id": "SMOKE", "text": "heavy smoke requires respiratory protection"},
    {"chunk_id": "NOISE", "text": "cafeteria maintenance schedule"},
]
QUERY = "electrical fire power isolation"


class FailingEmbeddingProvider(MockEmbeddingProvider):
    provider = "mock_failure"

    def embed(self, texts: list[str]) -> list[list[float]]:
        raise RuntimeError("intentional offline provider failure")


class FailingReranker:
    provider = "mock_failure"

    def rerank(self, query: str, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        raise RuntimeError("intentional offline reranker failure")


def _run(seed: int, *, reranker: Any | None = None, embedding: Any | None = None) -> tuple[dict[str, Any], float]:
    provider = embedding or MockEmbeddingProvider(32, seed=seed)
    retriever = HybridRetriever(RECORDS, embedding_provider=provider, reranker=reranker or MockReranker())
    started = time.perf_counter()
    result = retriever.retrieve(QUERY, top_k=4)
    return result, round((time.perf_counter() - started) * 1000.0, 6)


def _ranks(result: dict[str, Any]) -> dict[str, int]:
    return {str(item["chunk_id"]): index for index, item in enumerate(result["matches"], 1)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="outputs/escp_integration/evaluation/dense_reranker_validation.json")
    args = parser.parse_args()
    first, first_ms = _run(20260717)
    repeated, repeated_ms = _run(20260717)
    different, different_ms = _run(20260718)
    no_reranker, no_reranker_ms = _run(20260717, reranker=type("Disabled", (), {"provider": "disabled", "rerank": lambda self, query, items: list(items)})())
    dense_failure, dense_failure_ms = _run(20260717, embedding=FailingEmbeddingProvider(32, seed=20260717))
    reranker_failure, reranker_failure_ms = _run(20260717, reranker=FailingReranker())
    ranks = _ranks(first)
    before = {
        str(item["chunk_id"]): int(item.get("original_rank") or index)
        for index, item in enumerate(first["matches"], 1)
    }
    rank_delta = {identifier: before.get(identifier, rank) - rank for identifier, rank in ranks.items()}
    target = "POWER"
    payload = {
        "schema_version": "escp-offline-provider-validation-v1",
        "production_status": {"dense": "disabled", "reranker": "disabled"},
        "experiment_provider_type": "deterministic_mock",
        "mock_dense_status": "executed",
        "mock_reranker_status": "executed",
        "real_dense_status": "not_executed",
        "real_reranker_status": "not_executed",
        "mock_dense": {
            "provider_manifest": first["dense_manifest"],
            "provider_fingerprint": first["dense_manifest"]["model_hash"],
            "index_fingerprint": first["index_fingerprint"],
            "same_seed_reproducible": first["matches"] == repeated["matches"],
            "different_seed_changes_scores_or_order": first["matches"] != different["matches"],
            "representation": "sha256_byte_vector_mock",
            "real_dense_model": False,
        },
        "mock_reranker": {
            "provider": first["reranker_provider"],
            "before_ranks": before,
            "after_ranks": ranks,
            "rank_delta": rank_delta,
        },
        "retrieval_metrics": {
            "bm25_only_rank": _ranks(no_reranker).get(target),
            "hybrid_rank": ranks.get(target),
            "reranker_before_rank": before.get(target),
            "reranker_after_rank": ranks.get(target),
            "rank_delta": rank_delta.get(target),
            "recall_at_3_delta": int(ranks.get(target, 99) <= 3) - int(_ranks(no_reranker).get(target, 99) <= 3),
        },
        "fallback_validation": {
            "dense_provider_failure_degraded": dense_failure.get("degraded_mode") is True,
            "dense_failure_reason": dense_failure.get("degradation_reason"),
            "reranker_provider_failure_fallback": reranker_failure.get("reranker_fallback") is True,
        },
        "latency_ms": {
            "mock_first": first_ms, "mock_same_seed": repeated_ms,
            "mock_different_seed": different_ms, "bm25_hybrid_no_reranker": no_reranker_ms,
            "dense_failure_fallback": dense_failure_ms, "reranker_failure_fallback": reranker_failure_ms,
        },
        "records_sha256": hashlib.sha256(json.dumps(RECORDS, sort_keys=True).encode()).hexdigest(),
        "local_model_status": "not_executed",
        "remote_api_status": "disabled",
        "paid_api_calls": 0,
        "paper_eligible": False,
        "real_world_execution_allowed": False,
    }
    path = ROOT / args.output
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"same_seed": payload["mock_dense"]["same_seed_reproducible"], "dense_fallback": payload["fallback_validation"]["dense_provider_failure_degraded"], "reranker_fallback": payload["fallback_validation"]["reranker_provider_failure_fallback"]}, indent=2))
    return 0 if all((payload["mock_dense"]["same_seed_reproducible"], payload["fallback_validation"]["dense_provider_failure_degraded"], payload["fallback_validation"]["reranker_provider_failure_fallback"])) else 1


raise SystemExit(main())
