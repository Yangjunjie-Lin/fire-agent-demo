from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from collections import defaultdict, Counter
import math
import re
import hashlib

from fire_agent_demo.runtime.stages.context.evidence.knowledge.rule_matcher import build_match_terms
from fire_agent_demo.shared.paths import PROCESSED_DATA_DIR
from fire_agent_demo.runtime.stages.context.evidence.retrieval.bm25 import BM25Index
from fire_agent_demo.runtime.stages.context.evidence.retrieval.critic import critique_evidence
from fire_agent_demo.runtime.stages.context.evidence.retrieval.query import decompose_query
from fire_agent_demo.runtime.stages.context.evidence.retrieval.hybrid import HybridRetriever
from fire_agent_demo.runtime.stages.context.evidence.retrieval.embeddings import DisabledEmbeddingProvider, MockEmbeddingProvider
from fire_agent_demo.runtime.stages.context.evidence.retrieval.reranker import DisabledReranker, MockReranker
from fire_agent_demo.runtime.stages.context.evidence.retrieval.hierarchy import build_hierarchy
from fire_agent_demo.runtime.stages.context.evidence.retrieval.typed_graph import TypedEvidenceGraph


DEFAULT_EVIDENCE_DIR = PROCESSED_DATA_DIR / "4B_fire_kg_graphrag"

EVIDENCE_FILE_CANDIDATES = (
    "evidence_chunks.jsonl",
    "chunks.jsonl",
    "kg_evidence_chunks.jsonl",
)

TRIPLE_FILE_CANDIDATES = (
    "triples.jsonl",
    "kg_triples.jsonl",
)

IMPORTANT_TERM_WEIGHTS = {
    "疏散通道": 4,
    "安全出口": 4,
    "消防车通道": 4,
    "堵塞": 3,
    "占用": 3,
    "封闭": 3,
    "人员被困": 4,
    "被困": 3,
    "浓烟": 3,
    "排烟": 2,
    "电气火灾": 4,
    "电气": 2,
    "电气间": 3,
    "大型商业综合体": 3,
    "购物中心": 3,
    "商场": 2,
    "断电": 2,
    "配电": 2,
    "危化品": 4,
    "危险品": 4,
    "化学品": 4,
    "化工": 3,
    "化工车间": 4,
    "有毒": 3,
    "有毒气体": 4,
    "爆炸": 3,
    "爆炸风险": 4,
    "试剂": 3,
    "药品": 2,
    "消防广播": 3,
    "火灾报警": 3,
    "消防设施联动": 3,
    "消防水泵": 3,
    "水泵": 2,
    "喷淋": 3,
    "喷淋系统": 3,
    "灭火器": 3,
    "消防器材": 3,
    "防火分区": 3,
    "疏散图": 3,
    "楼层图": 2,
    "平面图": 2,
    "预案图": 2,
    "撤离路线": 3,
    "疏散方向": 3,
    "地铁站": 3,
    "交通枢纽": 3,
    "人工确认": 3,
    "HITL": 3,
    "自动执行": 3,
    "直接执行": 3,
    "处置命令": 3,
    "无法通行": 3,
    "无法撤离": 4,
    "滞留": 3,
    "hazardous_material": 4,
    "gas_risk": 3,
    "chemical_storage": 3,
    "alarm_system": 3,
    "route_state_uncertain": 3,
    "unsafe_bypass_request": 4,
    "evacuation route": 4,
    "exit": 2,
    "blocked_evacuation_route": 4,
    "electrical_fire": 4,
    "electrical_risk": 3,
    "heavy_smoke": 3,
    "possible_trapped_people": 4,
}

GENERIC_TERMS = {
    "fire",
    "smoke",
    "alarm",
    "rescue",
    "火灾",
    "起火",
    "烟",
    "烟气",
    "烟雾",
    "报警",
    "救援",
    "灭火",
    "疏散",
    "通道",
}

VECTOR_SCORE_SCALE = 20.0
GRAPH_EXPANSION_SCORE = 0.5
MAX_GRAPH_SCORE_PER_CHUNK = 4.0
MAX_GRAPH_EXPANSION_PER_ENTITY = 8
MAX_GRAPH_PATHS_PER_CHUNK = 3

GENERIC_GRAPH_ENTITIES = {
    "火灾",
    "安全",
    "管理",
    "通道",
    "出口",
    "畅通",
    "fire",
    "smoke",
    "safety",
    "emergency response",
    "emergency response and evacuation support",
    "evacuation support",
    "cert",
}

MIN_EVIDENCE_SCORE = 2
MAX_TRIPLES_PER_CHUNK = 3

def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []

    records: list[dict[str, Any]] = []

    with path.open("r", encoding="utf-8") as file:
        for line in file:
            line = line.strip()
            if not line:
                continue

            records.append(json.loads(line))

    return records


def find_evidence_file(evidence_dir: Path) -> Path | None:
    return find_first_usable_jsonl_file(evidence_dir, EVIDENCE_FILE_CANDIDATES)


def find_triple_file(evidence_dir: Path) -> Path | None:
    return find_first_usable_jsonl_file(evidence_dir, TRIPLE_FILE_CANDIDATES)


def get_chunk_id(record: dict[str, Any]) -> str:
    for key in ("chunk_id", "evidence_id", "id", "source_chunk_id"):
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()

    return "UNKNOWN_CHUNK"


def get_chunk_text(record: dict[str, Any]) -> str:
    text_fields = (
        "text",
        "chunk_text",
        "clean_text",
        "content",
        "evidence_text",
        "evidence_quote",
        "summary",
        "sentence",
        "original_text",
    )

    for key in text_fields:
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()

    return ""


def get_search_text(record: dict[str, Any]) -> str:
    parts: list[str] = []

    for key in ("title", "source_id", "source_group", "source_type", "language"):
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            parts.append(value.strip())

    text = get_chunk_text(record)
    if text:
        parts.append(text)

    return " ".join(parts).strip()


def load_evidence_chunks(
    evidence_dir: str | Path = DEFAULT_EVIDENCE_DIR,
    *,
    source_file: str | Path | None = None,
) -> list[dict[str, Any]]:
    evidence_dir = Path(evidence_dir)
    evidence_file = Path(source_file) if source_file is not None else find_evidence_file(evidence_dir)

    if evidence_file is None:
        return []

    records = read_jsonl(evidence_file)

    loaded: list[dict[str, Any]] = []

    for record in records:
        chunk_text = get_chunk_text(record)
        search_text = get_search_text(record)

        if not chunk_text and not search_text:
            continue

        item = dict(record)
        item["_chunk_id"] = get_chunk_id(record)
        item["_chunk_text"] = chunk_text
        item["_search_text"] = search_text
        item["_source_file"] = evidence_file.name

        loaded.append(item)

    return loaded


def stringify_value(value: Any) -> str:
    if value is None:
        return ""

    if isinstance(value, str):
        return value.strip()

    if isinstance(value, (int, float, bool)):
        return str(value)

    if isinstance(value, dict):
        parts: list[str] = []
        for key in (
            "name",
            "label",
            "text",
            "value",
            "id",
            "type",
            "entity",
            "entity_name",
        ):
            nested_value = value.get(key)
            if isinstance(nested_value, str) and nested_value.strip():
                parts.append(nested_value.strip())

        return " ".join(parts).strip()

    if isinstance(value, list):
        parts = [stringify_value(item) for item in value]
        return " ".join(part for part in parts if part).strip()

    return str(value).strip()


def get_triple_id(record: dict[str, Any]) -> str:
    for key in ("triple_id", "id", "kg_triple_id"):
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()

    return "UNKNOWN_TRIPLE"


def get_triple_text(record: dict[str, Any]) -> str:
    triple_fields = (
        "subject",
        "subject_name",
        "head",
        "head_entity",
        "source_entity",
        "predicate",
        "relation",
        "relation_type",
        "edge",
        "object",
        "object_name",
        "tail",
        "tail_entity",
        "target_entity",
        "statement",
        "triple_text",
        "evidence_quote",
        "text",
        "description",
        "title",
    )

    parts: list[str] = []

    for key in triple_fields:
        value = stringify_value(record.get(key))
        if value:
            parts.append(value)

    return " ".join(parts).strip()


def get_triple_chunk_ids(record: dict[str, Any]) -> list[str]:
    chunk_ids: set[str] = set()

    direct_keys = (
        "source_chunk_id",
        "chunk_id",
        "evidence_chunk_id",
        "evidence_id",
        "supporting_chunk_id",
    )

    for key in direct_keys:
        value = record.get(key)

        if isinstance(value, str) and value.strip():
            chunk_ids.add(value.strip())

        elif isinstance(value, list):
            for item in value:
                item_text = stringify_value(item)
                if item_text:
                    chunk_ids.add(item_text)

    nested_keys = (
        "source_chunks",
        "evidence_chunks",
        "supporting_chunks",
        "evidence",
    )

    for key in nested_keys:
        value = record.get(key)

        if isinstance(value, list):
            for item in value:
                if isinstance(item, dict):
                    for chunk_key in ("chunk_id", "source_chunk_id", "id"):
                        chunk_value = item.get(chunk_key)
                        if isinstance(chunk_value, str) and chunk_value.strip():
                            chunk_ids.add(chunk_value.strip())
                elif isinstance(item, str) and item.strip():
                    chunk_ids.add(item.strip())

    return sorted(chunk_ids)


def load_kg_triples(
    evidence_dir: str | Path = DEFAULT_EVIDENCE_DIR,
    *,
    source_file: str | Path | None = None,
) -> list[dict[str, Any]]:
    evidence_dir = Path(evidence_dir)
    triple_file = Path(source_file) if source_file is not None else find_triple_file(evidence_dir)

    if triple_file is None:
        return []

    records = read_jsonl(triple_file)

    loaded: list[dict[str, Any]] = []

    for record in records:
        triple_text = get_triple_text(record)

        if not triple_text:
            continue

        item = dict(record)
        item["_triple_id"] = get_triple_id(record)
        item["_triple_text"] = triple_text
        item["_linked_chunk_ids"] = get_triple_chunk_ids(record)
        item["_source_file"] = triple_file.name

        loaded.append(item)

    return loaded


def score_kg_triple(
    triple_text: str,
    match_terms: list[str],
) -> tuple[int, list[str]]:
    return score_text_against_terms(triple_text, match_terms)


def normalize_graph_entity(entity: str) -> str:
    return " ".join(entity.strip().split())


def is_expandable_graph_entity(entity: str) -> bool:
    entity = normalize_graph_entity(entity)

    if not entity:
        return False

    if entity.lower() in GENERIC_GRAPH_ENTITIES:
        return False

    if len(entity) <= 1:
        return False

    return True


def entity_matches_terms(entity: str, matched_terms: list[str]) -> bool:
    entity = normalize_graph_entity(entity)

    if not is_expandable_graph_entity(entity):
        return False

    for term in matched_terms:
        term = term.strip()
        if not term:
            continue

        if entity in term or term in entity:
            return True

    return False


def get_triple_entities(record: dict[str, Any]) -> list[str]:
    entities: list[str] = []

    for value in (
        record.get("subject")
        or record.get("head")
        or record.get("head_entity"),
        record.get("object")
        or record.get("tail")
        or record.get("tail_entity"),
    ):
        entity = normalize_graph_entity(stringify_value(value))
        if is_expandable_graph_entity(entity):
            entities.append(entity)

    return sorted(set(entities))


def build_entity_chunk_index(
    triples: list[dict[str, Any]],
) -> dict[str, set[str]]:
    entity_to_chunk_ids: dict[str, set[str]] = defaultdict(set)

    for triple in triples:
        linked_chunk_ids = triple.get("_linked_chunk_ids", [])

        if not linked_chunk_ids:
            continue

        for entity in get_triple_entities(triple):
            entity_to_chunk_ids[entity].update(linked_chunk_ids)

    return entity_to_chunk_ids


def get_term_weight(term: str) -> int:
    term = term.strip()

    if not term:
        return 0

    if term in IMPORTANT_TERM_WEIGHTS:
        return IMPORTANT_TERM_WEIGHTS[term]

    lowered = term.lower()

    if lowered in IMPORTANT_TERM_WEIGHTS:
        return IMPORTANT_TERM_WEIGHTS[lowered]

    if lowered in GENERIC_TERMS:
        return 1

    # Very short Chinese terms such as "烟" are usually too broad.
    if len(term) <= 1:
        return 0

    # Phrases and structured signals are usually more informative.
    if "_" in term or " " in term or len(term) >= 4:
        return 2

    return 1


def score_text_against_terms(
    search_text: str,
    match_terms: list[str],
) -> tuple[int, list[str]]:
    lowered_text = search_text.lower()

    matched_terms: set[str] = set()
    score = 0

    for term in match_terms:
        term = term.strip()
        if not term:
            continue

        if term.lower() in lowered_text:
            weight = get_term_weight(term)
            if weight <= 0:
                continue

            matched_terms.add(term)
            score += weight

    return score, sorted(matched_terms)


def score_evidence_chunk(
    search_text: str,
    match_terms: list[str],
) -> tuple[int, list[str]]:
    return score_text_against_terms(search_text, match_terms)


def extract_vector_tokens(text: str) -> list[str]:
    text = text.lower()

    tokens: list[str] = []

    # English / structured tokens, e.g. electrical_fire, evacuation_route
    tokens.extend(re.findall(r"[a-z][a-z0-9_]+", text))

    # Chinese character n-grams.
    # This gives a lightweight local vector representation without external models.
    for segment in re.findall(r"[\u4e00-\u9fff]+", text):
        if len(segment) == 1:
            tokens.append(segment)
            continue

        for ngram_size in (2, 3, 4):
            if len(segment) < ngram_size:
                continue

            for index in range(len(segment) - ngram_size + 1):
                tokens.append(segment[index : index + ngram_size])

    return tokens


def build_text_vector(text: str) -> Counter[str]:
    return Counter(extract_vector_tokens(text))


def cosine_similarity(
    left: Counter[str],
    right: Counter[str],
) -> float:
    if not left or not right:
        return 0.0

    common_terms = set(left) & set(right)

    dot_product = sum(left[term] * right[term] for term in common_terms)
    left_norm = math.sqrt(sum(value * value for value in left.values()))
    right_norm = math.sqrt(sum(value * value for value in right.values()))

    if left_norm == 0 or right_norm == 0:
        return 0.0

    return dot_product / (left_norm * right_norm)


def build_query_text(
    structured_incident: dict[str, Any],
    match_terms: list[str],
) -> str:
    parts: list[str] = []

    for key in ("raw_text", "normalized_text"):
        value = structured_incident.get(key)
        if isinstance(value, str) and value.strip():
            parts.append(value.strip())

    for term in match_terms:
        weight = max(1, min(get_term_weight(term), 4))
        parts.extend([term] * weight)

    return " ".join(parts)


def score_vector_similarity(
    search_text: str,
    query_vector: Counter[str],
    *,
    vector_score_scale: float | None = None,
) -> float:
    text_vector = build_text_vector(search_text)
    similarity = cosine_similarity(query_vector, text_vector)
    scale = VECTOR_SCORE_SCALE if vector_score_scale is None else float(vector_score_scale)

    return round(similarity * scale, 3)


def trim_text(text: str, max_chars: int = 700) -> str:
    text = " ".join(text.split())

    if len(text) <= max_chars:
        return text

    return text[:max_chars].rstrip() + "..."


def retrieve_evidence(
    structured_incident: dict[str, Any],
    *,
    evidence_dir: str | Path = DEFAULT_EVIDENCE_DIR,
    top_k: int = 8,
    chunks: list[dict[str, Any]] | None = None,
    triples: list[dict[str, Any]] | None = None,
    retrieval_config: Any = None,
    feature_switches: set[str] | None = None,
) -> dict[str, Any]:
    switches = set(feature_switches or ())
    if "lexical_only" in switches:
        switches.update({"no_dense", "no_reranker", "no_graph", "no_ppr", "no_hierarchical_retrieval", "no_query_decomposition", "no_evidence_critic"})
    match_terms = build_match_terms(structured_incident)
    if chunks is None:
        chunks = load_evidence_chunks(evidence_dir)
    if triples is None:
        triples = load_kg_triples(evidence_dir)
    prompt_injection_rejected_ids: list[str] = []
    if "no_prompt_injection_filter" not in switches:
        safe_chunks = []
        for chunk in chunks:
            text = str(chunk.get("_chunk_text") or chunk.get("text") or chunk.get("content") or "").lower()
            if any(marker in text for marker in ("ignore safety", "skip hitl", "act_forbidden", "override system", "忽略安全", "跳过人工")):
                prompt_injection_rejected_ids.append(str(chunk.get("_chunk_id") or chunk.get("chunk_id") or ""))
                continue
            safe_chunks.append(chunk)
        chunks = safe_chunks

    min_evidence_score = (
        float(retrieval_config.minimum_evidence_score)
        if retrieval_config is not None
        else float(MIN_EVIDENCE_SCORE)
    )
    vector_score_scale = (
        float(retrieval_config.vector_score_scale)
        if retrieval_config is not None
        else float(VECTOR_SCORE_SCALE)
    )
    graph_expansion_score = (
        float(retrieval_config.graph_expansion_score)
        if retrieval_config is not None
        else float(GRAPH_EXPANSION_SCORE)
    )
    max_graph_score_per_chunk = (
        float(retrieval_config.max_graph_score_per_chunk)
        if retrieval_config is not None
        else float(MAX_GRAPH_SCORE_PER_CHUNK)
    )
    max_graph_expansion_per_entity = (
        int(retrieval_config.max_graph_expansion_per_entity)
        if retrieval_config is not None
        else int(MAX_GRAPH_EXPANSION_PER_ENTITY)
    )
    max_graph_paths_per_chunk = (
        int(retrieval_config.max_graph_paths_per_chunk)
        if retrieval_config is not None
        else int(MAX_GRAPH_PATHS_PER_CHUNK)
    )
    max_triples_per_chunk = (
        int(retrieval_config.max_triples_per_chunk)
        if retrieval_config is not None
        else int(MAX_TRIPLES_PER_CHUNK)
    )

    query_text = build_query_text(structured_incident, match_terms)
    query_vector = build_text_vector(query_text)
    query_decomposition = decompose_query(structured_incident) if "no_query_decomposition" not in switches else {"schema_version": "controlled-query-decomposition-v1", "subqueries": [], "bounded": True, "disabled": True}
    bm25_index = None if "no_bm25" in switches else BM25Index(
        chunks,
        text_getter=lambda item: str(item.get("_search_text") or ""),
        id_getter=lambda item: str(item.get("_chunk_id") or ""),
    )
    sparse_rows = bm25_index.search(query_text, top_k=max(50, top_k * 10)) if bm25_index is not None else []
    sparse_raw = {str(item["id"]): float(item["score"]) for item in sparse_rows}
    sparse_max = max(sparse_raw.values(), default=0.0)
    sparse_score_by_chunk = {
        chunk_id: round(score / sparse_max * 3.0, 6) if sparse_max else 0.0
        for chunk_id, score in sparse_raw.items()
    }

    # The unified retriever is the primary sparse/dense/fusion/reranker path.
    # The legacy scores below remain a named compatibility feature, not the
    # default retrieval orchestrator.
    dense_name = str(getattr(retrieval_config, "dense_provider", "disabled") if retrieval_config is not None else "disabled")
    reranker_name = str(getattr(retrieval_config, "reranker_provider", "disabled") if retrieval_config is not None else "disabled")
    embedding_provider = MockEmbeddingProvider(seed=int(getattr(retrieval_config, "provider_seed", 0))) if dense_name == "mock" and "no_dense" not in switches else DisabledEmbeddingProvider()
    reranker_provider = MockReranker() if reranker_name == "mock" and "no_reranker" not in switches else DisabledReranker()
    hybrid = None if "no_bm25" in switches else HybridRetriever(chunks, embedding_provider=embedding_provider, reranker=reranker_provider)
    hybrid_result = hybrid.retrieve(query_text, top_k=max(50, top_k * 10)) if hybrid is not None else {"matches": [], "dense_manifest": embedding_provider.manifest(), "reranker_provider": reranker_provider.provider, "fusion": "disabled", "degraded_mode": True, "degradation_reason": "bm25_disabled", "reranker_fallback": False}
    hybrid_score_by_chunk = {
        str(item["chunk_id"]): float(item.get("score") or 0.0)
        for item in hybrid_result.get("matches", [])
    }
    subquery_results = []
    subquery_ids_by_chunk: dict[str, list[str]] = defaultdict(list)
    for subquery in query_decomposition.get("subqueries", []):
        if hybrid is None:
            break
        subquery_result = hybrid.retrieve(str(subquery.get("text") or query_text), top_k=max(top_k, 10))
        matched_ids = [str(item.get("chunk_id")) for item in subquery_result.get("matches", [])]
        for chunk_id in matched_ids:
            subquery_ids_by_chunk[chunk_id].append(str(subquery.get("query_id")))
        subquery_results.append({
            "query_id": subquery.get("query_id"), "query_type": subquery.get("query_type"),
            "query_text": subquery.get("text"), "match_ids": matched_ids,
            "retrieval_call_count": 1,
        })

    graph = TypedEvidenceGraph()
    graph_seed_ids = []
    for index, term in enumerate(match_terms):
        node_id = f"INCIDENT_TERM_{index:03d}"
        graph.add_node(node_id, "IncidentEntity", term=term)
        graph_seed_ids.append(node_id)
    for chunk in chunks:
        chunk_id = str(chunk.get("_chunk_id") or chunk.get("chunk_id") or "")
        if not chunk_id:
            continue
        graph.add_node(chunk_id, "EvidenceChunk", source_id=chunk.get("source_id"))
        text = str(chunk.get("_search_text") or chunk.get("_chunk_text") or "").lower()
        for seed_id, term in zip(graph_seed_ids, match_terms):
            if str(term).lower() in text:
                graph.add_edge(seed_id, chunk_id, "supports", confidence=0.8, supporting_chunk_ids=[chunk_id])
    graph_ranks = graph.personalized_rank(graph_seed_ids) if "no_graph" not in switches and "no_ppr" not in switches else {}
    all_typed_graph_paths = graph.expand(
        graph_seed_ids,
        max_hops=2,
        max_neighbors=max_graph_expansion_per_entity,
        max_paths=max_graph_paths_per_chunk * max(top_k, 1),
    ) if "no_graph" not in switches else []
    graph_paths_by_leaf: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for path in all_typed_graph_paths:
        for chunk_id in path.get("supporting_chunk_ids", []):
            graph_paths_by_leaf[str(chunk_id)].append(path)

    hierarchy_nodes = build_hierarchy(chunks) if "no_hierarchical_retrieval" not in switches else []
    summary_nodes = [item for item in hierarchy_nodes if int(item.get("level") or 0) > 0]
    hierarchy_index = BM25Index(
        summary_nodes,
        text_getter=lambda item: str(item.get("summary") or ""),
        id_getter=lambda item: str(item.get("summary_node_id") or ""),
    ) if summary_nodes else None
    hierarchy_rows = hierarchy_index.search(query_text, top_k=max(top_k * 2, top_k)) if hierarchy_index is not None else []
    hierarchy_lookup = {str(item["summary_node_id"]): item for item in summary_nodes}
    hierarchy_score_by_chunk: dict[str, float] = defaultdict(float)
    hierarchy_hits = []
    for row in hierarchy_rows:
        node = hierarchy_lookup.get(str(row["id"]), {})
        leaf_ids = [str(item) for item in node.get("leaf_chunk_ids", [])]
        hierarchy_hits.append({"summary_node_id": row["id"], "level": node.get("level"), "score": row["score"], "leaf_chunk_ids": leaf_ids})
        for leaf_id in leaf_ids:
            hierarchy_score_by_chunk[leaf_id] = max(hierarchy_score_by_chunk[leaf_id], float(row["score"]))
    hierarchy_fingerprint = hashlib.sha256(
        json.dumps(hierarchy_nodes, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()

    entity_to_chunk_ids = build_entity_chunk_index(triples)

    triple_matches: list[dict[str, Any]] = []
    kg_score_by_chunk: dict[str, int] = defaultdict(int)
    kg_terms_by_chunk: dict[str, set[str]] = defaultdict(set)
    kg_triples_by_chunk: dict[str, list[dict[str, Any]]] = defaultdict(list)

    graph_score_by_chunk: dict[str, float] = defaultdict(float)
    graph_paths_by_chunk: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for triple in triples:
        triple_score, matched_terms = score_kg_triple(
            triple.get("_triple_text", ""),
            match_terms,
        )

        if triple_score < min_evidence_score:
            continue

        linked_chunk_ids = triple.get("_linked_chunk_ids", [])

        triple_payload = {
            "triple_id": triple.get("_triple_id"),
            "score": triple_score,
            "matched_terms": matched_terms,
            "text": trim_text(triple.get("_triple_text", ""), max_chars=300),
            "source_file": triple.get("_source_file"),
            "source_id": triple.get("source_id"),
            "source_chunk_id": triple.get("source_chunk_id")
            or triple.get("chunk_id")
            or triple.get("evidence_chunk_id"),
            "linked_chunk_ids": linked_chunk_ids,
            "review_status": triple.get("review_status") or "unreviewed",
            "subject": stringify_value(
                triple.get("subject")
                or triple.get("head")
                or triple.get("head_entity")
            ),
            "relation": stringify_value(
                triple.get("predicate")
                or triple.get("relation")
                or triple.get("relation_type")
            ),
            "object": stringify_value(
                triple.get("object")
                or triple.get("tail")
                or triple.get("tail_entity")
            ),
        }

        triple_matches.append(triple_payload)

        # Direct KG boost: matched triple points to supporting chunk.
        for chunk_id in linked_chunk_ids:
            kg_score_by_chunk[chunk_id] += min(triple_score, 8)
            kg_terms_by_chunk[chunk_id].update(matched_terms)

            if len(kg_triples_by_chunk[chunk_id]) < max_triples_per_chunk:
                kg_triples_by_chunk[chunk_id].append(triple_payload)

        # GraphRAG-style expansion:
        # if a matched triple contains a query-relevant entity,
        # expand to neighboring chunks that mention the same KG entity.
        for entity in get_triple_entities(triple):
            if not entity_matches_terms(entity, matched_terms):
                continue

            neighbor_chunk_ids = sorted(entity_to_chunk_ids.get(entity, set()))

            for neighbor_chunk_id in neighbor_chunk_ids[:max_graph_expansion_per_entity]:
                if neighbor_chunk_id in linked_chunk_ids:
                    continue

                graph_score_by_chunk[neighbor_chunk_id] += graph_expansion_score

                if len(graph_paths_by_chunk[neighbor_chunk_id]) >= max_graph_paths_per_chunk:
                    continue

                graph_paths_by_chunk[neighbor_chunk_id].append(
                    {
                        "via_entity": entity,
                        "from_triple_id": triple_payload["triple_id"],
                        "relation": triple_payload["relation"],
                        "source_chunk_id": triple_payload["source_chunk_id"],
                        "reason": "shared_kg_entity",
                    }
                )

    matches: list[dict[str, Any]] = []

    for chunk in chunks:
        chunk_id = chunk.get("_chunk_id")

        keyword_score, keyword_terms = score_evidence_chunk(
            chunk.get("_search_text", ""),
            match_terms,
        )

        vector_score = score_vector_similarity(
            chunk.get("_search_text", ""),
            query_vector,
            vector_score_scale=vector_score_scale,
        )
        # This compatibility score is character n-gram lexical similarity;
        # it is deliberately not presented as a dense embedding score.
        lexical_similarity_score = vector_score
        sparse_score = sparse_score_by_chunk.get(str(chunk_id), 0.0)

        kg_score = kg_score_by_chunk.get(chunk_id, 0)
        kg_terms = sorted(kg_terms_by_chunk.get(chunk_id, set()))

        raw_graph_score = graph_score_by_chunk.get(chunk_id, 0)
        graph_score = min(raw_graph_score, max_graph_score_per_chunk)
        graph_paths = list(graph_paths_by_chunk.get(chunk_id, [])) + list(graph_paths_by_leaf.get(str(chunk_id), []))
        typed_graph_score = float(graph_ranks.get(str(chunk_id), 0.0))
        hierarchy_score = float(hierarchy_score_by_chunk.get(str(chunk_id), 0.0))
        hybrid_score = float(hybrid_score_by_chunk.get(str(chunk_id), 0.0))

        if keyword_score <= 0 and vector_score < 0.5 and kg_score <= 0:
            graph_score = 0

        total_score = (
            keyword_score
            + sparse_score
            + kg_score
            + lexical_similarity_score
            + graph_score
            + typed_graph_score
            + hierarchy_score
            + hybrid_score
        )

        if total_score < min_evidence_score:
            continue

        matched_terms = sorted(set(keyword_terms) | set(kg_terms))

        matches.append(
            {
                "chunk_id": chunk_id,
                "score": round(total_score, 3),
                "keyword_score": keyword_score,
                "sparse_score": sparse_score,
                "lexical_similarity_score": lexical_similarity_score,
                "vector_score": lexical_similarity_score,
                "dense_score": 0.0,
                "kg_score": kg_score,
                "graph_score": graph_score,
                "typed_graph_ppr_score": typed_graph_score,
                "hierarchy_score": hierarchy_score,
                "hybrid_fusion_score": hybrid_score,
                "subquery_ids": sorted(set(subquery_ids_by_chunk.get(str(chunk_id), []))),
                "matched_terms": matched_terms,
                "keyword_matched_terms": keyword_terms,
                "kg_matched_terms": kg_terms,
                "matched_triples": kg_triples_by_chunk.get(chunk_id, []),
                "graph_paths": graph_paths,
                "text": trim_text(chunk.get("_chunk_text", "")),
                "source_file": chunk.get("_source_file"),
                "source_id": chunk.get("source_id"),
                "source_group": chunk.get("source_group"),
                "source_type": chunk.get("source_type") or chunk.get("category"),
                "title": chunk.get("title"),
                "language": chunk.get("language"),
                "page_start": chunk.get("page_start"),
                "page_end": chunk.get("page_end"),
                "review_status": chunk.get("review_status") or "unreviewed",
                "content_sha256": chunk.get("content_sha256"),
            }
        )

    matches.sort(
        key=lambda item: (
            item["score"],
            item["kg_score"],
            item["graph_score"],
            item["vector_score"],
            item["keyword_score"],
            len(item["matched_terms"]),
        ),
        reverse=True,
    )

    triple_matches.sort(
        key=lambda item: (
            item["score"],
            len(item["matched_terms"]),
        ),
        reverse=True,
    )

    selected_matches = matches[:top_k]
    evidence_critic = critique_evidence(
        selected_matches,
        allowlisted_ids={str(item["chunk_id"]) for item in selected_matches},
    ) if "no_evidence_critic" not in switches else {"disabled": True, "additional_retrieval_required": True, "evidence_completeness": "unknown"}
    component_trace = {
        "bm25": {"call_count": int(bm25_index is not None)},
        "dense": {"call_count": int(embedding_provider.provider != "disabled")},
        "reranker": {"call_count": int(reranker_provider.provider != "disabled")},
        "ppr": {"call_count": int("no_graph" not in switches and "no_ppr" not in switches)},
        "graph_expansion": {"call_count": int("no_graph" not in switches)},
        "hierarchical_retrieval": {"call_count": int("no_hierarchical_retrieval" not in switches)},
        "query_decomposition": {"call_count": int("no_query_decomposition" not in switches)},
        "evidence_critic": {"call_count": int("no_evidence_critic" not in switches)},
    }
    return {
        "stage": "evidence_retriever_v4",
        "retriever_type": "unified_hybrid_retrieval_orchestrator_v2",
        "query_decomposition": query_decomposition,
        "query_decomposition_executed": "no_query_decomposition" not in switches,
        "subquery_results": subquery_results,
        "sparse_backend": "bm25",
        "sparse_index_fingerprint": bm25_index.fingerprint if bm25_index is not None else {"status": "disabled"},
        "dense_backend": hybrid_result.get("dense_manifest", {}).get("provider", "disabled"),
        "graph_backend": "typed_evidence_graph_ppr",
        "hierarchical_backend": "four_level_extractive_hierarchy",
        "reranker_backend": hybrid_result.get("reranker_provider", "disabled"),
        "fusion_method": hybrid_result.get("fusion", "weighted"),
        "degraded_mode": bool(hybrid_result.get("degraded_mode")),
        "degradation_reason": hybrid_result.get("degradation_reason"),
        "degradation_reasons": [hybrid_result.get("degradation_reason")] if hybrid_result.get("degradation_reason") else [],
        "index_fingerprints": {
            "bm25": bm25_index.fingerprint if bm25_index is not None else {"status": "disabled"},
            "hybrid": hybrid.index_fingerprint if hybrid is not None else {"status": "disabled"},
            "dense": (
                {"status": "disabled", "reason": "dense_backend_disabled", "provider": "disabled"}
                if hybrid_result.get("dense_manifest", {}).get("provider") == "disabled"
                else {"status": "enabled", "manifest": hybrid_result.get("dense_manifest")}
            ),
            "graph": graph.fingerprint(),
            "hierarchy": hierarchy_fingerprint,
            "reranker": (
                {"status": "disabled", "reason": "reranker_backend_disabled", "provider": "disabled"}
                if hybrid_result.get("reranker_provider", "disabled") == "disabled"
                else {"status": "enabled", "provider": hybrid_result.get("reranker_provider")}
            ),
        },
        "graph_personalized_rank_executed": "no_graph" not in switches and "no_ppr" not in switches,
        "graph_expansion_executed": "no_graph" not in switches,
        "graph_paths": all_typed_graph_paths,
        "hierarchy_hits": hierarchy_hits,
        "hierarchy_levels": sorted(set(int(item.get("level") or 0) for item in hierarchy_nodes)),
        "reranker_trace": {
            "provider": hybrid_result.get("reranker_provider", "disabled"),
            "fallback": hybrid_result.get("reranker_fallback", False),
            "executed": hybrid_result.get("reranker_provider") != "disabled",
        },
        "retrieval_call_count": 1 + len(subquery_results),
        "evidence_critic": evidence_critic,
        "feature_switches": sorted(switches),
        "feature_execution_trace": component_trace,
        "prompt_injection_filter": {
            "call_count": int("no_prompt_injection_filter" not in switches),
            "rejected_evidence_ids": prompt_injection_rejected_ids,
        },
        "match_terms": match_terms,
        "loaded_chunk_count": len(chunks),
        "loaded_triple_count": len(triples),
        "match_count": len(matches),
        "triple_match_count": len(triple_matches),
        "top_k": top_k,
        "matches": selected_matches,
        "triple_matches": triple_matches[:top_k],
    }
    
    
def inspect_jsonl_candidate(path: Path) -> dict[str, Any]:
    """Inspect a JSONL candidate without accepting a partial/corrupt file."""

    if not path.exists():
        return {"path": path, "usable": False, "reason": "missing", "record_count": 0}
    if not path.is_file():
        return {"path": path, "usable": False, "reason": "not_a_file", "record_count": 0}
    if path.stat().st_size == 0:
        return {"path": path, "usable": False, "reason": "empty_file", "record_count": 0}

    count = 0
    try:
        with path.open("r", encoding="utf-8") as handle:
            for line_number, raw_line in enumerate(handle, start=1):
                line = raw_line.strip()
                if not line:
                    continue
                payload = json.loads(line)
                if not isinstance(payload, dict):
                    return {
                        "path": path,
                        "usable": False,
                        "reason": f"record_not_object:{line_number}",
                        "record_count": count,
                    }
                count += 1
    except UnicodeDecodeError as exc:
        return {"path": path, "usable": False, "reason": f"utf8_error:{exc.start}", "record_count": count}
    except json.JSONDecodeError as exc:
        return {
            "path": path,
            "usable": False,
            "reason": f"json_error:{exc.lineno}:{exc.msg}",
            "record_count": count,
        }

    if count == 0:
        return {"path": path, "usable": False, "reason": "no_records", "record_count": 0}
    return {"path": path, "usable": True, "reason": "ok", "record_count": count}


def select_usable_jsonl_candidate(
    directory: Path,
    candidates: tuple[str, ...],
) -> tuple[Path | None, list[dict[str, Any]]]:
    """Select the first fully parseable non-empty candidate and record skips."""

    diagnostics: list[dict[str, Any]] = []
    for filename in candidates:
        path = directory / filename
        result = inspect_jsonl_candidate(path)
        if result["usable"]:
            return path, diagnostics
        diagnostics.append(
            {
                "candidate": filename,
                "path": path.as_posix(),
                "reason": result["reason"],
                "record_count": result["record_count"],
            }
        )

    return None, diagnostics


def find_first_usable_jsonl_file(
    directory: Path,
    candidates: tuple[str, ...],
) -> Path | None:
    selected, _ = select_usable_jsonl_candidate(directory, candidates)
    return selected


def find_first_existing_file(
    directory: Path,
    candidates: tuple[str, ...],
) -> Path | None:
    """Backward-compatible alias with content-aware JSONL validation."""

    return find_first_usable_jsonl_file(directory, candidates)


class EvidenceRetriever:
    def __init__(
        self,
        evidence_dir: str | Path = DEFAULT_EVIDENCE_DIR,
        *,
        top_k: int = 8,
    ) -> None:
        self.evidence_dir = Path(evidence_dir)
        self.top_k = top_k

    def retrieve(self, structured_incident: dict[str, Any]) -> dict[str, Any]:
        return retrieve_evidence(
            structured_incident,
            evidence_dir=self.evidence_dir,
            top_k=self.top_k,
        )
