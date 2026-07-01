"""SQLite persistence for documents, GraphRAG-ready evidence and the Fire KG."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Iterable

from .data_pipeline import ChunkRecord, DocumentRecord, PageRecord


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS sources (
    source_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('regulation', 'sop', 'case', 'unknown')),
    source_url TEXT,
    access_date TEXT,
    file_type TEXT NOT NULL,
    raw_path TEXT NOT NULL,
    content_sha256 TEXT NOT NULL,
    byte_size INTEGER NOT NULL,
    page_count INTEGER NOT NULL,
    extraction_method TEXT NOT NULL,
    extraction_status TEXT NOT NULL CHECK (extraction_status IN ('ready', 'duplicate', 'needs_ocr', 'needs_attachment', 'metadata_only', 'error')),
    language TEXT NOT NULL,
    text_char_count INTEGER NOT NULL,
    duplicate_of TEXT REFERENCES sources(source_id),
    source_group TEXT,
    issues_json TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS pages (
    source_id TEXT NOT NULL REFERENCES sources(source_id) ON DELETE CASCADE,
    page_number INTEGER NOT NULL CHECK (page_number >= 1),
    text TEXT NOT NULL,
    char_count INTEGER NOT NULL,
    extraction_method TEXT NOT NULL,
    quality_status TEXT NOT NULL,
    ocr_confidence REAL CHECK (ocr_confidence IS NULL OR (ocr_confidence >= 0 AND ocr_confidence <= 1)),
    PRIMARY KEY (source_id, page_number)
);

CREATE TABLE IF NOT EXISTS chunks (
    chunk_id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES sources(source_id) ON DELETE CASCADE,
    page_start INTEGER NOT NULL,
    page_end INTEGER NOT NULL,
    text TEXT NOT NULL,
    content_sha256 TEXT NOT NULL,
    char_count INTEGER NOT NULL,
    token_estimate INTEGER NOT NULL,
    language TEXT NOT NULL,
    quality_status TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chunks_source_page ON chunks(source_id, page_start);

CREATE TABLE IF NOT EXISTS entities (
    entity_id TEXT PRIMARY KEY,
    entity_type TEXT NOT NULL,
    canonical_name TEXT NOT NULL,
    aliases_json TEXT NOT NULL DEFAULT '[]',
    attributes_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'candidate' CHECK (status IN ('candidate', 'validated', 'rejected')),
    UNIQUE(entity_type, canonical_name)
);

CREATE TABLE IF NOT EXISTS relations (
    relation_id TEXT PRIMARY KEY,
    source_entity_id TEXT NOT NULL REFERENCES entities(entity_id),
    relation_type TEXT NOT NULL,
    target_entity_id TEXT NOT NULL REFERENCES entities(entity_id),
    confidence REAL NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
    status TEXT NOT NULL DEFAULT 'candidate' CHECK (status IN ('candidate', 'validated', 'rejected')),
    valid_from TEXT,
    valid_to TEXT,
    attributes_json TEXT NOT NULL DEFAULT '{}',
    CHECK (source_entity_id <> target_entity_id)
);
CREATE INDEX IF NOT EXISTS idx_relations_source ON relations(source_entity_id, relation_type);
CREATE INDEX IF NOT EXISTS idx_relations_target ON relations(target_entity_id, relation_type);

CREATE TABLE IF NOT EXISTS evidence_links (
    evidence_id TEXT PRIMARY KEY,
    chunk_id TEXT NOT NULL REFERENCES chunks(chunk_id) ON DELETE CASCADE,
    entity_id TEXT REFERENCES entities(entity_id) ON DELETE CASCADE,
    relation_id TEXT REFERENCES relations(relation_id) ON DELETE CASCADE,
    quote TEXT NOT NULL,
    page_number INTEGER NOT NULL,
    extraction_method TEXT NOT NULL,
    confidence REAL NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
    CHECK (entity_id IS NOT NULL OR relation_id IS NOT NULL)
);

CREATE TABLE IF NOT EXISTS stable_rules (
    rule_id TEXT PRIMARY KEY,
    rule_kind TEXT NOT NULL,
    condition_json TEXT NOT NULL,
    action_text TEXT NOT NULL,
    risk_level TEXT NOT NULL CHECK (risk_level IN ('low', 'medium', 'high', 'prohibited_auto')),
    requires_human INTEGER NOT NULL CHECK (requires_human IN (0, 1)),
    source_chunk_id TEXT NOT NULL REFERENCES chunks(chunk_id),
    status TEXT NOT NULL DEFAULT 'candidate' CHECK (status IN ('candidate', 'validated', 'rejected'))
);

CREATE TABLE IF NOT EXISTS dynamic_facts (
    fact_id TEXT PRIMARY KEY,
    subject TEXT NOT NULL,
    predicate TEXT NOT NULL,
    object_json TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    source_tool TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chunk_translations (
    translation_id TEXT PRIMARY KEY,
    chunk_id TEXT NOT NULL REFERENCES chunks(chunk_id) ON DELETE CASCADE,
    source_language TEXT NOT NULL,
    target_language TEXT NOT NULL,
    translated_text TEXT NOT NULL,
    translator TEXT NOT NULL,
    translator_version TEXT NOT NULL,
    terminology_version TEXT NOT NULL,
    quality_status TEXT NOT NULL DEFAULT 'candidate' CHECK (quality_status IN ('candidate', 'reviewed', 'rejected')),
    created_at TEXT NOT NULL,
    UNIQUE(chunk_id, target_language, translator_version, terminology_version)
);

CREATE TABLE IF NOT EXISTS entity_labels (
    entity_id TEXT NOT NULL REFERENCES entities(entity_id) ON DELETE CASCADE,
    language TEXT NOT NULL,
    label TEXT NOT NULL,
    is_preferred INTEGER NOT NULL DEFAULT 0 CHECK (is_preferred IN (0, 1)),
    label_source TEXT NOT NULL,
    PRIMARY KEY (entity_id, language, label)
);
"""


def connect_database(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database(connection: sqlite3.Connection) -> None:
    connection.executescript(SCHEMA_SQL)
    try:
        connection.execute(
            "CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(chunk_id UNINDEXED, text, content='chunks', content_rowid='rowid')"
        )
    except sqlite3.OperationalError:
        pass


def replace_corpus(
    connection: sqlite3.Connection,
    documents: Iterable[DocumentRecord],
    pages: Iterable[PageRecord],
    chunks: Iterable[ChunkRecord],
) -> None:
    document_list = list(documents)
    page_list = list(pages)
    chunk_list = list(chunks)
    with connection:
        connection.execute("DELETE FROM evidence_links")
        connection.execute("DELETE FROM stable_rules")
        connection.execute("DELETE FROM chunks")
        connection.execute("DELETE FROM pages")
        connection.execute("DELETE FROM sources")
        # Insert canonical sources before duplicates to satisfy the self FK.
        ordered_documents = sorted(document_list, key=lambda item: item.duplicate_of is not None)
        connection.executemany(
            """INSERT INTO sources VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                (
                    item.source_id,
                    item.title,
                    item.category,
                    item.source_url,
                    item.access_date,
                    item.file_type,
                    item.raw_path,
                    item.content_sha256,
                    item.byte_size,
                    item.page_count,
                    item.extraction_method,
                    item.extraction_status,
                    item.language,
                    item.text_char_count,
                    item.duplicate_of,
                    item.source_group,
                    json.dumps(item.issues, ensure_ascii=False),
                )
                for item in ordered_documents
            ],
        )
        connection.executemany(
            "INSERT INTO pages VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    item.source_id,
                    item.page_number,
                    item.text,
                    item.char_count,
                    item.extraction_method,
                    item.quality_status,
                    item.ocr_confidence,
                )
                for item in page_list
            ],
        )
        connection.executemany(
            "INSERT INTO chunks VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    item.chunk_id,
                    item.source_id,
                    item.page_start,
                    item.page_end,
                    item.text,
                    item.content_sha256,
                    item.char_count,
                    item.token_estimate,
                    item.language,
                    item.quality_status,
                )
                for item in chunk_list
            ],
        )
        try:
            connection.execute("INSERT INTO chunks_fts(chunks_fts) VALUES('rebuild')")
        except sqlite3.OperationalError:
            pass


def database_counts(connection: sqlite3.Connection) -> dict[str, int]:
    tables = (
        "sources", "pages", "chunks", "entities", "relations", "evidence_links",
        "chunk_translations", "entity_labels",
    )
    return {table: connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in tables}
