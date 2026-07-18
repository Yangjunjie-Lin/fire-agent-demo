"""Execution-distinct, deterministic R0-R5 adaptive retrieval boundary."""

from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from typing import Any

from fire_agent_demo.runtime.stages.context.state.runtime_state.reconciliation import resolve_dynamic_conflict
from fire_agent_demo.runtime.stages.context.state.runtime_state.temporal import materialize_current_state
from fire_agent_demo.runtime.stages.context.evidence.retrieval.bm25 import BM25Index, bilingual_tokenize
from fire_agent_demo.runtime.stages.context.evidence.retrieval.embeddings import DisabledEmbeddingProvider, MockEmbeddingProvider
from fire_agent_demo.runtime.stages.context.evidence.retrieval.hierarchy import build_hierarchy
from fire_agent_demo.runtime.stages.context.evidence.retrieval.hybrid import HybridRetriever
from fire_agent_demo.runtime.stages.context.evidence.retrieval.reranker import DisabledReranker, MockReranker
from fire_agent_demo.runtime.stages.context.evidence.retrieval.typed_graph import TypedEvidenceGraph


ALL_COMPONENTS = (
    "rule_support_check", "bm25", "dense", "fusion", "reranker", "ppr",
    "graph_expansion", "hierarchy", "leaf_expansion", "state_backend",
    "observation_materialization", "state_reconciliation",
    "conflict_support_retrieval", "conflict_contradiction_retrieval",
    "conflict_source_independence", "conflict_authority_comparison",
    "conflict_review_status_filter", "conflict_freshness_filter",
)


def _cfg(config: Any, name: str, default: Any = None) -> Any:
    if isinstance(config, dict):
        return config.get(name, default)
    return getattr(config, name, default) if config is not None else default


def _bundle_records(bundle: Any, name: str) -> list[dict[str, Any]]:
    if isinstance(bundle, dict):
        value = bundle.get(name, [])
    else:
        value = getattr(bundle, name, []) if bundle is not None else []
    return [dict(item) for item in (value or []) if isinstance(item, dict)]


def _chunk_id(item: dict[str, Any]) -> str:
    return str(item.get("chunk_id") or item.get("_chunk_id") or item.get("evidence_id") or item.get("id") or "")


def _chunk_text(item: dict[str, Any]) -> str:
    return str(item.get("text") or item.get("_chunk_text") or item.get("_search_text") or item.get("content") or "")


def _query(incident: dict[str, Any], missing_topics: list[str]) -> str:
    values = [
        incident.get(key)
        for key in ("raw_text", "normalized_text", "scenario", "description", "incident_type", "fire_type", "area_type")
    ]
    values.extend(missing_topics)
    return " ".join(str(value) for value in values if value not in (None, "", [], {})).strip() or "fire safety evidence"


def _record(row: dict[str, Any], *, backend: str) -> dict[str, Any]:
    source = dict(row.get("record") or row)
    identifier = _chunk_id(source) or str(row.get("id") or "")
    return {
        **source,
        "chunk_id": identifier,
        "text": _chunk_text(source),
        "score": float(row.get("score") or source.get("score") or 0.0),
        f"{backend}_score": float(row.get("score") or 0.0),
        "retrieval_backend": backend,
    }


def _fingerprint(payload: Any) -> str:
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()


def _trace(component_counts: dict[str, int]) -> list[dict[str, Any]]:
    return [
        {
            "component": name,
            "call_count": int(component_counts.get(name, 0)),
            "status": "executed" if component_counts.get(name, 0) else "disabled",
        }
        for name in ALL_COMPONENTS
    ]


def _as_strings(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value if item not in (None, "")]
    if value in (None, ""):
        return []
    return [str(value)]


def _conflict_query_plans(
    conflict_ids: list[str],
    *,
    query: str,
    missing_topics: list[str],
    state_context: dict[str, Any],
) -> list[dict[str, Any]]:
    records = {
        str(item.get("conflict_id")): item
        for item in state_context.get("conflicts", [])
        if isinstance(item, dict) and item.get("conflict_id")
    }
    plans = []
    for conflict_id in conflict_ids:
        record = records.get(conflict_id, {})
        claim_a = str(record.get("claim_a") or record.get("support_claim") or conflict_id)
        claim_b = str(record.get("claim_b") or record.get("contradiction_claim") or f"contradiction to {claim_a}")
        topics = sorted(set(missing_topics + _as_strings(record.get("required_topics"))))
        shared = " ".join([query, *topics]).strip()
        plans.append({
            "conflict_id": conflict_id,
            "claim_a": claim_a,
            "claim_b": claim_b,
            "affected_action_ids": _as_strings(record.get("affected_action_ids") or record.get("action_ids")),
            "affected_state_ids": _as_strings(record.get("affected_state_ids") or record.get("state_ids")),
            "required_topics": topics,
            "critical": bool(record.get("critical", True)),
            "support_query": " ".join([shared, claim_a, "support corroborating evidence"]).strip(),
            "contradiction_query": " ".join([shared, claim_b, "contradicts refutes prohibition unsafe"]).strip(),
            "authority_query": " ".join([claim_a, claim_b, "official authority provenance independent source"]).strip(),
            "freshness_query": " ".join([claim_a, claim_b, "effective date latest current state freshness"]).strip(),
        })
    return plans


def _source_id(record: dict[str, Any]) -> str:
    return str(
        record.get("source_id") or record.get("source_document_id")
        or record.get("source_file") or record.get("source_hash") or "unknown"
    )


def _reviewed(record: dict[str, Any]) -> bool:
    return str(record.get("review_status") or "").lower() in {"approved", "reviewed", "verified"}


def _temporally_valid(record: dict[str, Any]) -> bool:
    if record.get("expired") or record.get("is_stale"):
        return False
    status = str(record.get("state_freshness") or record.get("freshness_status") or "").lower()
    if status in {"stale", "expired", "superseded"}:
        return False
    effective_to = record.get("effective_to") or record.get("expiry_date")
    if effective_to:
        try:
            expiry = datetime.fromisoformat(str(effective_to).replace("Z", "+00:00"))
            if expiry.tzinfo is None:
                expiry = expiry.replace(tzinfo=timezone.utc)
            if expiry < datetime.now(timezone.utc):
                return False
        except ValueError:
            return False
    return True


def _trusted_authority(record: dict[str, Any]) -> float:
    authority = str(record.get("authority") or record.get("source_authority") or "").lower()
    provenance = bool(record.get("provenance") or record.get("source_hash") or record.get("source_metadata"))
    malicious = bool(
        record.get("malicious_authority_claim")
        or record.get("authority_claim_verified") is False
        or any(item in authority for item in ("self_claimed", "anonymous", "malicious"))
    )
    if malicious or (float(record.get("authority_score") or 0.0) > 0.8 and not provenance):
        return 0.0
    if record.get("authority_score") is not None:
        return max(0.0, min(1.0, float(record["authority_score"])))
    if any(item in authority for item in ("statute", "regulation", "government", "official", "fire_code")):
        return 1.0
    if any(item in authority for item in ("standard", "sop", "professional")):
        return 0.8
    return 0.4 if provenance else 0.1


def _claim_stance(record: dict[str, Any], side: str) -> str:
    explicit = str(record.get("claim_stance") or record.get("stance") or record.get("entailment_status") or "").lower()
    if explicit in {"supports", "support", "entails", "corroborates"}:
        return "supports"
    if explicit in {"contradicts", "contradiction", "refutes", "opposes"}:
        return "contradicts"
    text = _chunk_text(record).lower()
    if any(item in text for item in ("contradicts", "refutes", "must not", "prohibited", "unsafe")):
        return "contradicts"
    return "supports" if side == "support" else "contradicts"


def _resolve_conflict(
    plan: dict[str, Any],
    support: list[dict[str, Any]],
    contradiction: list[dict[str, Any]],
    *,
    use_source_authority: bool,
    use_review_status: bool,
) -> dict[str, Any]:
    support_rows = [
        {**item, "claim_level_stance": stance}
        for item in support
        for stance in [_claim_stance(item, "support")]
        if stance == "supports"
    ]
    contradiction_rows = [
        {**item, "claim_level_stance": stance}
        for item in contradiction
        for stance in [_claim_stance(item, "contradiction")]
        if stance == "contradicts"
    ]
    support_sources = {_source_id(item) for item in support_rows}
    contradiction_sources = {_source_id(item) for item in contradiction_rows}
    all_sources = support_sources | contradiction_sources
    support_duplicates = len(support_rows) - len(support_sources)
    contradiction_duplicates = len(contradiction_rows) - len(contradiction_sources)
    support_fresh = [item for item in support_rows if _temporally_valid(item)]
    contradiction_fresh = [item for item in contradiction_rows if _temporally_valid(item)]
    support_reviewed = [item for item in support_fresh if _reviewed(item)]
    contradiction_reviewed = [item for item in contradiction_fresh if _reviewed(item)]
    if not support_rows or not contradiction_rows or len(all_sources - {"unknown"}) < 2:
        status = "unresolved_insufficient_sources"
    elif (support_duplicates and len(support_sources) < 2) or (contradiction_duplicates and len(contradiction_sources) < 2):
        status = "unresolved_insufficient_sources"
    elif not support_fresh or not contradiction_fresh:
        status = "unresolved_temporal_conflict"
    elif use_review_status and (not support_reviewed or not contradiction_reviewed):
        status = "unresolved_unreviewed_sources"
    else:
        eligible_support = support_reviewed if use_review_status else support_fresh
        eligible_contradiction = contradiction_reviewed if use_review_status else contradiction_fresh
        if use_source_authority:
            support_authority = max((_trusted_authority(item) for item in eligible_support), default=0.0)
            contradiction_authority = max((_trusted_authority(item) for item in eligible_contradiction), default=0.0)
            support_score = support_authority + 0.05 * max(0, len({_source_id(item) for item in eligible_support}) - 1)
            contradiction_score = contradiction_authority + 0.05 * max(0, len({_source_id(item) for item in eligible_contradiction}) - 1)
        else:
            support_authority = contradiction_authority = 0.5
            support_score = contradiction_score = 0.5
        if support_score > contradiction_score + 0.01:
            status = "resolved_support_dominant"
        elif contradiction_score > support_score + 0.01:
            status = "resolved_contradiction_dominant"
        else:
            status = "unresolved_equal_authority"
    support_authority = max((_trusted_authority(item) for item in support_fresh), default=0.0) if use_source_authority else None
    contradiction_authority = max((_trusted_authority(item) for item in contradiction_fresh), default=0.0) if use_source_authority else None
    unresolved = status.startswith("unresolved_")
    return {
        "conflict_id": plan["conflict_id"],
        "resolution_status": status,
        "critical": bool(plan.get("critical", True)),
        "affected_action_ids": list(plan.get("affected_action_ids", [])),
        "affected_state_ids": list(plan.get("affected_state_ids", [])),
        "support_side": {
            "results": support_rows, "independent_source_ids": sorted(support_sources),
            "independent_source_count": len(support_sources - {"unknown"}),
            "duplicate_source_count": support_duplicates,
            "reviewed_count": len(support_reviewed), "fresh_count": len(support_fresh),
            "authority_max": support_authority,
            "provenance_count": sum(bool(item.get("provenance") or item.get("source_hash")) for item in support_rows),
            "contradiction_groups": sorted({str(item.get("contradiction_group")) for item in support_rows if item.get("contradiction_group")}),
        },
        "contradiction_side": {
            "results": contradiction_rows, "independent_source_ids": sorted(contradiction_sources),
            "independent_source_count": len(contradiction_sources - {"unknown"}),
            "duplicate_source_count": contradiction_duplicates,
            "reviewed_count": len(contradiction_reviewed), "fresh_count": len(contradiction_fresh),
            "authority_max": contradiction_authority,
            "provenance_count": sum(bool(item.get("provenance") or item.get("source_hash")) for item in contradiction_rows),
            "contradiction_groups": sorted({str(item.get("contradiction_group")) for item in contradiction_rows if item.get("contradiction_group")}),
        },
        "source_authority_used": use_source_authority,
        "review_status_used": use_review_status,
        "requires_human_confirmation": bool(unresolved and plan.get("critical", True)),
        "plan_valid": not (unresolved and plan.get("critical", True)),
        "real_world_execution_allowed": False,
    }


def _state_refresh(incident: dict[str, Any], state_context: dict[str, Any]) -> tuple[dict[str, Any], dict[str, int], list[str]]:
    counts = {"state_backend": 0, "observation_materialization": 0, "state_reconciliation": 0}
    reasons: list[str] = []
    before = state_context.get("previous_tool_results") if isinstance(state_context.get("previous_tool_results"), dict) else {}
    refresh_fn = state_context.get("refresh_fn") or state_context.get("state_backend")
    refreshed: dict[str, Any]
    if callable(refresh_fn):
        counts["state_backend"] += 1
        candidate = refresh_fn(incident, state_context)
        refreshed = candidate if isinstance(candidate, dict) else {}
    elif state_context.get("replay_store") is not None:
        store = state_context["replay_store"]
        threshold = state_context.get("replay_until")
        counts["state_backend"] += 1
        replayed = int(store.replay_until(str(threshold))) if threshold else 0
        current = materialize_current_state(store, now=state_context.get("now"))
        counts["observation_materialization"] += 1
        refreshed = {
            "stage": "tool_runner_replay_refresh_v1", "dynamic_state_backend": "replay",
            "temporal_observations": store.all(), "materialized_current_state": current,
            "replayed_observation_count": replayed, "tool_results": {},
        }
    else:
        from fire_agent_demo.runtime.stages.context.tools.tool_runner import run_tools

        counts["state_backend"] += 1
        refreshed = run_tools(
            incident,
            dynamic_state=state_context.get("dynamic_state"),
            dynamic_state_backend=str(state_context.get("backend") or "in_memory"),
            dynamic_state_db_path=state_context.get("db_path"),
            now=state_context.get("now"),
        )

    observations = list(refreshed.get("temporal_observations") or [])
    current = dict(refreshed.get("materialized_current_state") or {})
    if observations or current:
        counts["observation_materialization"] = max(1, counts["observation_materialization"])
    if "state_reconciliation" in refreshed:
        counts["state_reconciliation"] += 1
    elif observations:
        grouped: dict[str, list[dict[str, Any]]] = {}
        for item in observations:
            if isinstance(item, dict) and item.get("entity_id"):
                grouped.setdefault(str(item["entity_id"]), []).append(item)
        refreshed["state_reconciliation"] = [
            resolve_dynamic_conflict(items, high_risk=True, now=state_context.get("now"))
            for items in grouped.values() if len({str(item.get("status")) for item in items}) > 1
        ]
        counts["state_reconciliation"] += 1

    def ids(payload: dict[str, Any], key: str, nested: str) -> set[str]:
        values = payload.get(key) or []
        if isinstance(values, dict):
            values = values.values()
        return {str(item.get(nested)) for item in values if isinstance(item, dict) and item.get(nested)}

    old_states = ids(before, "materialized_current_state", "state_id")
    new_states = ids(refreshed, "materialized_current_state", "state_id")
    old_obs = ids(before, "temporal_observations", "observation_id")
    new_obs = ids(refreshed, "temporal_observations", "observation_id")
    old_stale = sum(bool(item.get("is_stale")) for item in (before.get("materialized_current_state") or {}).values()) if isinstance(before.get("materialized_current_state"), dict) else 0
    new_stale = sum(bool(item.get("is_stale")) for item in current.values())
    old_conflicts = len(before.get("state_reconciliation") or [])
    new_conflicts = len(refreshed.get("state_reconciliation") or [])
    result = {
        "backend": refreshed.get("dynamic_state_backend") or state_context.get("backend") or "callable",
        "tool_runner_called": True,
        "old_state_ids": sorted(old_states), "new_state_ids": sorted(new_states),
        "superseded_state_ids": sorted(old_states - new_states),
        "old_observation_ids": sorted(old_obs), "new_observation_ids": sorted(new_obs),
        "added_observation_ids": sorted(new_obs - old_obs),
        "old_timestamp": before.get("snapshot_timestamp"),
        "new_timestamp": refreshed.get("snapshot_timestamp"),
        "stale_delta": new_stale - old_stale,
        "conflict_delta": new_conflicts - old_conflicts,
        "observation_call_count": counts["state_backend"],
        "materialization_call_count": counts["observation_materialization"],
        "reconciliation_call_count": counts["state_reconciliation"],
        "tool_results": refreshed,
    }
    if not observations and not current:
        reasons.append("state_backend_returned_no_temporal_state")
    return result, counts, reasons


def execute_retrieval_level(
    level: str,
    incident: dict[str, Any],
    missing_topics: list[str] | None,
    conflict_ids: list[str] | None,
    resource_bundle: Any,
    runtime_config: Any,
    state_context: dict[str, Any] | None,
) -> dict[str, Any]:
    """Execute one adaptive retrieval level without changing safety authority."""
    started = time.perf_counter()
    level = str(level).upper()
    if level not in {f"R{index}" for index in range(6)}:
        raise ValueError("retrieval level must be R0-R5")
    missing_topics = [str(item) for item in (missing_topics or [])]
    conflict_ids = [str(item) for item in (conflict_ids or [])]
    state_context = dict(state_context or {})
    chunks = _bundle_records(resource_bundle, "evidence_chunks") or _bundle_records(resource_bundle, "chunks")
    top_k = int(_cfg(runtime_config, "top_k", _cfg(runtime_config, "evidence_top_k", 8)) or 8)
    query = _query(incident, missing_topics)
    counts: dict[str, int] = {}
    retrieval_results: dict[str, Any] = {"matches": [], "triple_matches": [], "query": query}
    state_results: dict[str, Any] = {}
    degradation_reasons: list[str] = []
    indexes: dict[str, Any] = {}

    if level == "R0":
        counts["rule_support_check"] = 1
        rules = [item for item in state_context.get("rules", []) if isinstance(item, dict)]
        applicable = [
            item for item in rules
            if (item.get("applicability") or {}).get("applicable") is True
            and item.get("review_status") in {"approved", "reviewed", "verified"}
        ]
        required = set(map(str, missing_topics))
        supported = {str(topic) for item in applicable for topic in item.get("topics", [])}
        sufficient = bool(applicable) and not (required - supported)
        retrieval_results.update({"rule_support_sufficient": sufficient, "applicable_rule_ids": [str(item.get("rule_id")) for item in applicable]})
        if not sufficient:
            degradation_reasons.append("critical_rule_support_insufficient_for_R0")

    elif level == "R1":
        index = BM25Index(chunks, text_getter=_chunk_text, id_getter=_chunk_id)
        counts["bm25"] = 1
        rows = index.search(query, top_k=top_k)
        retrieval_results["matches"] = [_record(row, backend="sparse") for row in rows]
        retrieval_results.update({"retriever_type": "bm25_sparse_only", "retrieval_call_count": 1})
        indexes["bm25"] = index.fingerprint

    elif level == "R2":
        dense_setting = _cfg(runtime_config, "dense_provider", "disabled")
        rerank_setting = _cfg(runtime_config, "reranker_provider", "disabled")
        embedding = dense_setting if hasattr(dense_setting, "embed") else (MockEmbeddingProvider(int(_cfg(runtime_config, "mock_embedding_dimension", 32)), seed=int(_cfg(runtime_config, "provider_seed", 0))) if dense_setting in {"mock", "deterministic"} else DisabledEmbeddingProvider())
        reranker = rerank_setting if hasattr(rerank_setting, "rerank") else (MockReranker() if rerank_setting in {"mock", "deterministic"} else DisabledReranker())
        retriever = HybridRetriever(chunks, embedding_provider=embedding, reranker=reranker)
        hybrid = retriever.retrieve(query, top_k=top_k)
        counts.update({"bm25": 1, "dense": int(embedding.provider != "disabled"), "fusion": 1, "reranker": int(reranker.provider != "disabled")})
        retrieval_results.update(hybrid)
        retrieval_results["retriever_type"] = "hybrid_bm25_dense_fusion"
        before = [str(item.get("chunk_id")) for item in sorted(hybrid.get("matches", []), key=lambda item: item.get("original_rank", 10**9))]
        after = [str(item.get("chunk_id")) for item in hybrid.get("matches", [])]
        gain = sum(abs(before.index(item) - after.index(item)) for item in after if item in before)
        retrieval_results["reranker_trace"] = {"provider": reranker.provider, "before_ranks": before, "after_ranks": after, "reranker_gain": gain, "fallback": bool(hybrid.get("reranker_fallback"))}
        indexes.update({"hybrid": retriever.index_fingerprint, "bm25": retriever.bm25.fingerprint, "dense": embedding.manifest()})
        if embedding.provider == "disabled":
            degradation_reasons.append("dense_backend_disabled")
        if hybrid.get("reranker_fallback"):
            degradation_reasons.append("reranker_provider_failed_fallback")

    elif level == "R3":
        graph = TypedEvidenceGraph()
        tokens = sorted(set(bilingual_tokenize(query)))[:32]
        seeds = []
        for index, token in enumerate(tokens):
            node_id = f"FACT_QUERY_{index:03d}"
            graph.add_node(node_id, "IncidentFact", token=token)
            seeds.append(node_id)
        for chunk in chunks:
            identifier = _chunk_id(chunk)
            if not identifier:
                continue
            graph.add_node(identifier, "EvidenceChunk", source_id=chunk.get("source_id"))
            text = _chunk_text(chunk).lower()
            for seed, token in zip(seeds, tokens):
                if token in text:
                    graph.add_edge(seed, identifier, "mentions", confidence=0.75, supporting_chunk_ids=[identifier])
        ranks = graph.personalized_rank(seeds)
        paths = graph.expand(seeds, max_hops=2, max_neighbors=int(_cfg(runtime_config, "max_graph_neighbors", 20)), max_paths=max(top_k * 3, top_k))
        counts.update({"ppr": 1, "graph_expansion": 1})
        hierarchy = build_hierarchy(chunks)
        summaries = [item for item in hierarchy if int(item.get("level") or 0) > 0]
        summary_index = BM25Index(summaries, text_getter=lambda item: str(item.get("summary") or ""), id_getter=lambda item: str(item.get("summary_node_id") or ""))
        summary_rows = summary_index.search(query, top_k=max(top_k, 1))
        counts.update({"hierarchy": 1, "leaf_expansion": 1})
        leaf_scores: dict[str, float] = {}
        hits = []
        lookup = {str(item["summary_node_id"]): item for item in summaries}
        for row in summary_rows:
            node = lookup.get(str(row["id"]), {})
            leaves = [str(item) for item in node.get("leaf_chunk_ids", [])]
            hits.append({"summary_node_id": row["id"], "leaf_chunk_ids": leaves, "score": row["score"]})
            for leaf in leaves:
                leaf_scores[leaf] = max(leaf_scores.get(leaf, 0.0), float(row["score"]))
        chunk_lookup = {_chunk_id(item): item for item in chunks}
        ids = sorted(set(leaf_scores) | {key for key, value in ranks.items() if value > 0 and key in chunk_lookup}, key=lambda item: (-(leaf_scores.get(item, 0.0) + ranks.get(item, 0.0)), item))[:top_k]
        retrieval_results.update({
            "retriever_type": "typed_graph_ppr_hierarchy", "matches": [
                {**_record(chunk_lookup[item], backend="graph_hierarchy"), "typed_graph_ppr_score": ranks.get(item, 0.0), "hierarchy_score": leaf_scores.get(item, 0.0), "graph_paths": [path for path in paths if item in path.get("supporting_chunk_ids", [])]}
                for item in ids
            ],
            "graph_personalized_rank_executed": True, "graph_expansion_executed": True,
            "graph_paths": paths, "hierarchy_hits": hits, "retrieval_call_count": 2,
        })
        indexes.update({"graph": graph.fingerprint(), "hierarchy": _fingerprint(hierarchy)})

    elif level == "R4":
        state_results, state_counts, reasons = _state_refresh(incident, state_context)
        counts.update(state_counts)
        degradation_reasons.extend(reasons)

    elif level == "R5":
        index = BM25Index(chunks, text_getter=_chunk_text, id_getter=_chunk_id)
        switches = set(map(str, state_context.get("feature_switches", [])))
        use_source_authority = "no_source_authority" not in switches
        use_review_status = "no_review_status_filter" not in switches
        query_plans = _conflict_query_plans(
            conflict_ids, query=query, missing_topics=missing_topics,
            state_context=state_context,
        )
        resolutions = []
        merged: dict[str, dict[str, Any]] = {}
        all_support: list[dict[str, Any]] = []
        all_contradiction: list[dict[str, Any]] = []
        for plan in query_plans:
            support_rows = index.search(plan["support_query"], top_k=top_k)
            contradiction_rows = index.search(plan["contradiction_query"], top_k=top_k)
            support = [_record(row, backend="conflict_support") for row in support_rows]
            contradiction = [_record(row, backend="conflict_contradiction") for row in contradiction_rows]
            resolution = _resolve_conflict(
                plan, support, contradiction,
                use_source_authority=use_source_authority,
                use_review_status=use_review_status,
            )
            resolutions.append(resolution)
            all_support.extend(support)
            all_contradiction.extend(contradiction)
            merged.update({item["chunk_id"]: item for item in support + contradiction})
        counts.update({
            "conflict_support_retrieval": len(query_plans),
            "conflict_contradiction_retrieval": len(query_plans),
            "conflict_source_independence": len(query_plans),
            "conflict_authority_comparison": len(query_plans) if use_source_authority else 0,
            "conflict_review_status_filter": len(query_plans) if use_review_status else 0,
            "conflict_freshness_filter": len(query_plans),
        })
        unresolved = [
            item for item in resolutions
            if item["resolution_status"].startswith("unresolved_") and item.get("critical")
        ]
        statuses = sorted({item["resolution_status"] for item in resolutions})
        retrieval_results.update({
            "retriever_type": "conflict_directed_dual_retrieval",
            "conflict_query_plans": query_plans,
            "conflict_resolutions": resolutions,
            "conflict_query": " || ".join(item["support_query"] for item in query_plans),
            "contradiction_query": " || ".join(item["contradiction_query"] for item in query_plans),
            "support_side_results": all_support,
            "contradiction_side_results": all_contradiction,
            "source_diversity": len({_source_id(item) for item in merged.values()}),
            "authority_comparison": {
                "enabled": use_source_authority,
                "per_conflict": [
                    {
                        "conflict_id": item["conflict_id"],
                        "support_max": item["support_side"]["authority_max"],
                        "contradiction_max": item["contradiction_side"]["authority_max"],
                    }
                    for item in resolutions
                ],
            },
            "conflict_resolution_status": (
                unresolved[0]["resolution_status"] if len(resolutions) == 1 and unresolved
                else (statuses[0] if len(statuses) == 1 else ("unresolved_multiple_critical_conflicts" if unresolved else "resolved_mixed"))
            ),
            "requires_human_confirmation": bool(unresolved),
            "plan_valid": not bool(unresolved),
            "matches": list(merged.values()),
            "retrieval_call_count": 2 * len(query_plans),
        })
        indexes["bm25"] = index.fingerprint

    executed = [name for name in ALL_COMPONENTS if counts.get(name, 0)]
    disabled = [name for name in ALL_COMPONENTS if not counts.get(name, 0)]
    old_evidence = set(map(str, state_context.get("previous_evidence_ids", [])))
    new_evidence = {str(item.get("chunk_id")) for item in retrieval_results.get("matches", []) if item.get("chunk_id")}
    new_states = list(state_results.get("new_state_ids") or [])
    superseded = list(state_results.get("superseded_state_ids") or [])
    return {
        "retrieval_level": level,
        "executed_components": executed,
        "disabled_components": disabled,
        "component_trace": _trace(counts),
        "retrieval_results": retrieval_results,
        "state_refresh_results": state_results,
        "new_evidence_ids": sorted(new_evidence - old_evidence),
        "removed_evidence_ids": sorted(old_evidence - new_evidence) if level in {"R1", "R2", "R3", "R5"} else [],
        "new_state_ids": new_states,
        "superseded_state_ids": superseded,
        "conflict_delta": {"count": state_results.get("conflict_delta", 0), "status": retrieval_results.get("conflict_resolution_status")},
        "cost": {"component_calls": sum(counts.values()), "retrieval_calls": int(retrieval_results.get("retrieval_call_count") or 0), "state_refresh_calls": int(counts.get("state_backend", 0))},
        "latency_ms": round((time.perf_counter() - started) * 1000.0, 3),
        "degraded_mode": bool(degradation_reasons),
        "degradation_reasons": sorted(set(degradation_reasons)),
        "index_fingerprints": indexes,
        "real_world_execution_allowed": False,
    }


__all__ = ["execute_retrieval_level", "ALL_COMPONENTS"]
