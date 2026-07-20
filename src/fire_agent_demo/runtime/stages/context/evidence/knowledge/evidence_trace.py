from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from fire_agent_demo.runtime.stages.context.evidence.knowledge.evidence_retriever import (
    DEFAULT_EVIDENCE_DIR,
    get_chunk_id,
    get_chunk_text,
    stringify_value,
    trim_text,
)
from fire_agent_demo.shared.paths import PROCESSED_DATA_DIR


DEFAULT_CANDIDATE_KG_DB_PATH = PROCESSED_DATA_DIR / "fire_agent.db"

EVIDENCE_CHUNK_FILE_CANDIDATES = (
    "evidence_chunks.jsonl",
    "chunks.jsonl",
    "kg_evidence_chunks.jsonl",
)
ENTITY_FILE_CANDIDATES = (
    "entities.jsonl",
    "kg_entities.jsonl",
    "entity_candidates.jsonl",
)
RELATION_FILE_CANDIDATES = (
    "relations.jsonl",
    "kg_relations.jsonl",
    "relation_candidates.jsonl",
)
TRIPLE_FILE_CANDIDATES = (
    "triples.jsonl",
    "kg_triples.jsonl",
)
KG_METADATA_FILE_CANDIDATES = (
    "kg_metadata.json",
    "metadata.json",
)

SQLITE_EVIDENCE_CHUNK_TABLE_CANDIDATES = (
    "evidence_chunks",
    "kg_evidence_chunks",
    "candidate_evidence_chunks",
    "chunks",
)
SQLITE_ENTITY_TABLE_CANDIDATES = (
    "entities",
    "kg_entities",
    "candidate_entities",
)
SQLITE_RELATION_TABLE_CANDIDATES = (
    "relations",
    "kg_relations",
    "candidate_relations",
)
SQLITE_TRIPLE_TABLE_CANDIDATES = (
    "triples",
    "kg_triples",
    "candidate_triples",
)

TRACE_TEXT_FIELDS = (
    "evidence_quote",
    "supporting_quote",
    "quote",
    "text",
    "statement",
    "description",
    "triple_text",
    "relation_text",
    "summary",
)

SOURCE_ENTITY_FIELDS = (
    "source_entity",
    "subject",
    "subject_name",
    "head",
    "head_entity",
    "from_entity",
)

TARGET_ENTITY_FIELDS = (
    "target_entity",
    "object",
    "object_name",
    "tail",
    "tail_entity",
    "to_entity",
)

RELATION_TYPE_FIELDS = (
    "relation_type",
    "predicate",
    "relation",
    "edge",
)

CHUNK_ID_FIELDS = (
    "source_chunk_id",
    "chunk_id",
    "evidence_chunk_id",
    "evidence_id",
    "supporting_chunk_id",
)

RECORD_ID_FIELDS = (
    "triple_id",
    "relation_id",
    "edge_id",
    "id",
)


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


def read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}

    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload if isinstance(payload, dict) else {}


def find_first_existing_file(
    directory: Path,
    candidates: tuple[str, ...],
) -> Path | None:
    for filename in candidates:
        path = directory / filename
        if path.exists():
            return path

    return None


def read_sqlite_table(
    db_path: Path,
    table_names: str | tuple[str, ...],
) -> list[dict[str, Any]]:
    if not db_path.exists():
        return []

    candidates = (table_names,) if isinstance(table_names, str) else table_names

    connection = None

    try:
        connection = sqlite3.connect(db_path)
        connection.row_factory = sqlite3.Row

        for table_name in candidates:
            table_exists = connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
                (table_name,),
            ).fetchone()

            if table_exists is None:
                continue

            rows = connection.execute(f'SELECT * FROM "{table_name}"').fetchall()

            return [dict(row) for row in rows]

        return []

    except sqlite3.Error:
        return []

    finally:
        if connection is not None:
            connection.close()


def _record_text(
    record: dict[str, Any],
    fields: tuple[str, ...],
) -> str:
    for field in fields:
        value = stringify_value(record.get(field))
        if value:
            return value

    return ""


def _record_id(
    record: dict[str, Any],
    fallback_prefix: str,
    index: int,
) -> str:
    value = _record_text(record, RECORD_ID_FIELDS)

    if value:
        return value

    return f"{fallback_prefix.upper()}_{index:04d}"


def _record_chunk_id(record: dict[str, Any]) -> str | None:
    value = _record_text(record, CHUNK_ID_FIELDS)
    return value or None


def _record_confidence(
    record: dict[str, Any],
    default: float,
) -> float:
    value = record.get("confidence")

    if isinstance(value, bool):
        return default

    if isinstance(value, int | float):
        return round(max(0.0, min(float(value), 1.0)), 3)

    return default


def load_evidence_trace_assets(
    evidence_dir: str | Path = DEFAULT_EVIDENCE_DIR,
    *,
    candidate_kg_db_path: str | Path | None = DEFAULT_CANDIDATE_KG_DB_PATH,
) -> dict[str, Any]:
    evidence_dir = Path(evidence_dir)

    chunk_file = find_first_existing_file(
        evidence_dir,
        EVIDENCE_CHUNK_FILE_CANDIDATES,
    )
    entity_file = find_first_existing_file(
        evidence_dir,
        ENTITY_FILE_CANDIDATES,
    )
    relation_file = find_first_existing_file(
        evidence_dir,
        RELATION_FILE_CANDIDATES,
    )
    triple_file = find_first_existing_file(
        evidence_dir,
        TRIPLE_FILE_CANDIDATES,
    )
    metadata_file = find_first_existing_file(
        evidence_dir,
        KG_METADATA_FILE_CANDIDATES,
    )

    chunks = read_jsonl(chunk_file) if chunk_file else []
    entities = read_jsonl(entity_file) if entity_file else []
    relations = read_jsonl(relation_file) if relation_file else []
    triples = read_jsonl(triple_file) if triple_file else []
    kg_metadata = read_json(metadata_file) if metadata_file else {}

    sqlite_loaded = False
    db_path = Path(candidate_kg_db_path) if candidate_kg_db_path else None

    if db_path and db_path.exists():
        if not chunks:
            chunks = read_sqlite_table(
                db_path,
                SQLITE_EVIDENCE_CHUNK_TABLE_CANDIDATES,
            )
            sqlite_loaded = bool(chunks)

        if not entities:
            entities = read_sqlite_table(
                db_path,
                SQLITE_ENTITY_TABLE_CANDIDATES,
            )

        if not relations:
            relations = read_sqlite_table(
                db_path,
                SQLITE_RELATION_TABLE_CANDIDATES,
            )

        if not triples:
            triples = read_sqlite_table(
                db_path,
                SQLITE_TRIPLE_TABLE_CANDIDATES,
            )

    return {
        "stage": "evidence_trace_assets_v1",
        "evidence_dir": str(evidence_dir),
        "candidate_kg_db_path": str(db_path) if db_path else None,
        "sqlite_loaded": sqlite_loaded,
        "files": {
            "evidence_chunks": str(chunk_file) if chunk_file else None,
            "entities": str(entity_file) if entity_file else None,
            "relations": str(relation_file) if relation_file else None,
            "triples": str(triple_file) if triple_file else None,
            "kg_metadata": str(metadata_file) if metadata_file else None,
        },
        "evidence_chunks": chunks,
        "entities": entities,
        "relations": relations,
        "triples": triples,
        "kg_metadata": kg_metadata,
    }


def build_chunk_index(
    chunks: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    output: dict[str, dict[str, Any]] = {}

    for chunk in chunks:
        chunk_id = get_chunk_id(chunk)

        if chunk_id and chunk_id != "UNKNOWN_CHUNK":
            output[chunk_id] = chunk

    return output


def _trace_from_record(
    record: dict[str, Any],
    *,
    trace_index: int,
    record_kind: str,
    chunk_index: dict[str, dict[str, Any]],
) -> dict[str, Any] | None:
    source_entity = _record_text(record, SOURCE_ENTITY_FIELDS)
    target_entity = _record_text(record, TARGET_ENTITY_FIELDS)
    relation_type = _record_text(record, RELATION_TYPE_FIELDS)

    if not source_entity or not target_entity or not relation_type:
        return None

    chunk_id = _record_chunk_id(record)
    chunk = chunk_index.get(chunk_id or "", {})

    supporting_quote = _record_text(record, TRACE_TEXT_FIELDS)

    if not supporting_quote and chunk:
        supporting_quote = get_chunk_text(chunk)

    if not supporting_quote:
        supporting_quote = " ".join(
            part
            for part in (source_entity, relation_type, target_entity)
            if part
        )

    source_id = (
        stringify_value(record.get("source_id"))
        or stringify_value(chunk.get("source_id"))
        or None
    )

    return {
        "trace_id": f"TRACE_{trace_index:04d}",
        "record_kind": record_kind,
        "record_id": _record_id(record, record_kind, trace_index),
        "source_id": source_id,
        "chunk_id": chunk_id,
        "source_entity": source_entity,
        "relation_type": relation_type,
        "target_entity": target_entity,
        "supporting_quote": trim_text(supporting_quote, max_chars=260),
        "confidence": _record_confidence(
            record,
            1.0 if record_kind == "triple" else 0.8,
        ),
        "generation_method": "deterministic_local_kg_trace",
    }


def build_graph_traces(
    evidence_dir: str | Path = DEFAULT_EVIDENCE_DIR,
    *,
    candidate_kg_db_path: str | Path | None = DEFAULT_CANDIDATE_KG_DB_PATH,
    max_traces: int | None = None,
) -> dict[str, Any]:
    assets = load_evidence_trace_assets(
        evidence_dir,
        candidate_kg_db_path=candidate_kg_db_path,
    )
    chunk_index = build_chunk_index(assets["evidence_chunks"])

    traces: list[dict[str, Any]] = []
    seen_keys: set[tuple[str | None, str, str, str, str | None]] = set()

    for record_kind, records in (
        ("triple", assets["triples"]),
        ("relation", assets["relations"]),
    ):
        for record in records:
            trace = _trace_from_record(
                record,
                trace_index=len(traces) + 1,
                record_kind=record_kind,
                chunk_index=chunk_index,
            )

            if trace is None:
                continue

            key = (
                trace.get("chunk_id"),
                str(trace.get("source_entity") or ""),
                str(trace.get("relation_type") or ""),
                str(trace.get("target_entity") or ""),
                trace.get("record_id"),
            )

            if key in seen_keys:
                continue

            seen_keys.add(key)
            traces.append(trace)

            if max_traces is not None and len(traces) >= max_traces:
                break

        if max_traces is not None and len(traces) >= max_traces:
            break

    return {
        "stage": "graphrag_evidence_trace_v1",
        "mode": "local_jsonl_or_sqlite_graph_trace",
        "evidence_dir": str(Path(evidence_dir)),
        "loaded_chunk_count": len(assets["evidence_chunks"]),
        "loaded_entity_count": len(assets["entities"]),
        "loaded_relation_count": len(assets["relations"]),
        "loaded_triple_count": len(assets["triples"]),
        "trace_count": len(traces),
        "kg_metadata": assets["kg_metadata"],
        "traces": traces,
        "llm_used": False,
        "safety_boundary": {
            "evidence_bundle_is_assistive_explanation_only": True,
            "not_real_world_execution_authorization": True,
            "missing_evidence_means_local_kb_gap_only": True,
            "conflicting_evidence_requires_human_review": True,
        },
    }


def trace_search_text(trace: dict[str, Any]) -> str:
    return " ".join(
        stringify_value(trace.get(key))
        for key in (
            "source_id",
            "chunk_id",
            "source_entity",
            "relation_type",
            "target_entity",
            "supporting_quote",
        )
    ).lower()


def find_relevant_graph_traces(
    traces: list[dict[str, Any]],
    *,
    chunk_ids: list[str] | None = None,
    terms: list[str] | None = None,
    limit: int = 5,
) -> list[dict[str, Any]]:
    chunk_id_set = {
        str(chunk_id)
        for chunk_id in (chunk_ids or [])
        if chunk_id
    }
    clean_terms = [
        str(term).lower()
        for term in (terms or [])
        if str(term).strip()
    ]

    matches: list[dict[str, Any]] = []

    for trace in traces:
        trace_chunk_id = stringify_value(trace.get("chunk_id"))
        text = trace_search_text(trace)

        chunk_match = bool(chunk_id_set and trace_chunk_id in chunk_id_set)
        term_match = bool(
            clean_terms
            and any(term in text for term in clean_terms)
        )

        if not chunk_id_set and not clean_terms:
            continue

        if chunk_match or term_match:
            matches.append(dict(trace))

        if len(matches) >= limit:
            break

    return matches
