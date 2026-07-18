from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fire_agent_demo.control_planes.resource_refresh.data_pipeline import (
    ChunkRecord,
    DocumentRecord,
    PageRecord,
    build_quality_report,
    chunk_pages,
    export_clean_documents,
    extract_corpus,
    write_jsonl,
)
from fire_agent_demo.control_planes.resource_refresh.static_refresh_workflow import (
    DEFAULT_APPROVED_ITEMS_PATH,
)
from fire_agent_demo.shared.paths import REPO_ROOT


DEFAULT_RAW_ROOT = REPO_ROOT / "data" / "raw"
DEFAULT_BUILD_ROOT = REPO_ROOT / "data" / "interim" / "approved_static_ingestion_build"
DEFAULT_PROCESSED_4B_DIR = REPO_ROOT / "data" / "processed" / "4B_fire_kg_graphrag"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_jsonl(path: Path | str) -> list[dict[str, Any]]:
    path = Path(path)
    if not path.exists():
        return []

    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                continue
            value = json.loads(line)
            if isinstance(value, dict):
                records.append(value)
    return records


def write_json(path: Path | str, payload: dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
        newline="\n",
    )


def merge_evidence_records(
    existing_records: list[dict[str, Any]],
    new_records: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Replace refreshed sources while retaining the rest of the Knowledge-Evidence Context corpus."""

    merged: dict[str, dict[str, Any]] = {}
    refreshed_source_ids = {
        str(record.get("source_id"))
        for record in new_records
        if record.get("source_id")
    }

    retained_existing = [
        record
        for record in existing_records
        if str(record.get("source_id") or "") not in refreshed_source_ids
    ]
    for record in [*retained_existing, *new_records]:
        key = str(
            record.get("chunk_id")
            or "|".join(
                [
                    str(record.get("source_id") or ""),
                    str(record.get("content_sha256") or ""),
                    str(record.get("page_start") or ""),
                ]
            )
        )
        if not key:
            continue
        merged[key] = dict(record)

    return [merged[key] for key in sorted(merged)]


def approved_source_ids(approved_items_path: Path | str = DEFAULT_APPROVED_ITEMS_PATH) -> set[str]:
    source_ids: set[str] = set()
    for item in read_jsonl(approved_items_path):
        if item.get("approved_for_ingestion") is not True:
            continue
        source_id = item.get("source_id")
        if source_id:
            source_ids.add(str(source_id))
    return source_ids


def filter_documents_pages_chunks(
    documents: list[DocumentRecord],
    pages: list[PageRecord],
    chunks: list[ChunkRecord],
    *,
    selected_source_ids: set[str],
) -> tuple[list[DocumentRecord], list[PageRecord], list[ChunkRecord]]:
    if not selected_source_ids:
        return documents, pages, chunks

    return (
        [item for item in documents if item.source_id in selected_source_ids],
        [item for item in pages if item.source_id in selected_source_ids],
        [item for item in chunks if item.source_id in selected_source_ids],
    )


def build_document_index(documents: list[DocumentRecord]) -> dict[str, DocumentRecord]:
    return {document.source_id: document for document in documents}


def chunk_to_evidence_record(
    chunk: ChunkRecord,
    *,
    document_index: dict[str, DocumentRecord],
) -> dict[str, Any]:
    document = document_index.get(chunk.source_id)
    return {
        "chunk_id": chunk.chunk_id,
        "source_id": chunk.source_id,
        "source_group": document.source_group if document else chunk.source_id,
        "source_type": document.category if document else "unknown",
        "category": document.category if document else "unknown",
        "title": document.title if document else chunk.source_id,
        "language": chunk.language,
        "page_start": chunk.page_start,
        "page_end": chunk.page_end,
        "text": chunk.text,
        "content_sha256": chunk.content_sha256,
        "char_count": chunk.char_count,
        "token_estimate": chunk.token_estimate,
        "quality_status": chunk.quality_status,
        "raw_path": document.raw_path if document else None,
        "source_url": document.source_url if document else None,
        "record_type": "graphrag_ready_evidence_chunk_v1",
        "generated_by": "foundation.static_asset_builder.process_approved_static_assets",
    }


def build_evidence_records(
    documents: list[DocumentRecord],
    chunks: list[ChunkRecord],
) -> list[dict[str, Any]]:
    document_index = build_document_index(documents)
    return [
        chunk_to_evidence_record(chunk, document_index=document_index)
        for chunk in chunks
    ]


def dataclass_records(items: list[Any]) -> list[dict[str, Any]]:
    return [asdict(item) if hasattr(item, "__dataclass_fields__") else dict(item) for item in items]


def process_approved_static_assets(
    *,
    raw_root: Path | str = DEFAULT_RAW_ROOT,
    build_root: Path | str = DEFAULT_BUILD_ROOT,
    approved_items_path: Path | str = DEFAULT_APPROVED_ITEMS_PATH,
    approved_only: bool = True,
    fallback_to_all_when_no_approved: bool = False,
    promote_to_processed: bool = False,
    confirm_promote: bool = False,
    processed_4b_dir: Path | str = DEFAULT_PROCESSED_4B_DIR,
    rebuild_kg: bool = True,
    approval_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build draft Knowledge-Evidence Context GraphRAG-ready evidence chunks from approved static data.

    This step closes the offline refresh loop without silently overwriting stable
    processed assets. By default it writes only to `data/interim`. A processed
    Knowledge-Evidence Context evidence chunk file is updated only when both `promote_to_processed` and
    `confirm_promote` are true.
    """
    raw_root = Path(raw_root)
    build_root = Path(build_root)
    processed_4b_dir = Path(processed_4b_dir)

    selected_source_ids: set[str] = set()
    fallback_used = False
    source_filter: set[str] | None = None
    if approved_only:
        selected_source_ids = approved_source_ids(approved_items_path)
        if not selected_source_ids and fallback_to_all_when_no_approved:
            fallback_used = True
        elif selected_source_ids:
            source_filter = selected_source_ids

    documents, pages = extract_corpus(raw_root, source_ids=source_filter)
    chunks = chunk_pages(pages)

    if approved_only and selected_source_ids:
        documents, pages, chunks = filter_documents_pages_chunks(
            documents,
            pages,
            chunks,
            selected_source_ids=selected_source_ids,
        )

    evidence_records = build_evidence_records(documents, chunks)
    quality_report = build_quality_report(documents, chunks)

    documents_path = build_root / "documents.jsonl"
    pages_path = build_root / "pages.jsonl"
    chunks_path = build_root / "chunks.jsonl"
    evidence_chunks_path = build_root / "4B_fire_kg_graphrag" / "evidence_chunks.jsonl"
    clean_text_dir = build_root / "clean_documents"
    manifest_path = build_root / "manifest.json"

    write_jsonl(documents_path, documents)
    write_jsonl(pages_path, pages)
    write_jsonl(chunks_path, chunks)
    write_jsonl(evidence_chunks_path, evidence_records)
    clean_document_manifest = export_clean_documents(documents, pages, clean_text_dir)

    promoted_path: str | None = None
    processed_assets_modified = False
    promoted_evidence_record_count: int | None = None
    promoted_evidence_path: Path | None = None
    if promote_to_processed and confirm_promote:
        processed_4b_dir.mkdir(parents=True, exist_ok=True)
        promoted_evidence_path = processed_4b_dir / "evidence_chunks.jsonl"
        existing_evidence_records = read_jsonl(promoted_evidence_path)
        promoted_records = merge_evidence_records(
            existing_evidence_records,
            evidence_records,
        )
        write_jsonl(promoted_evidence_path, promoted_records)
        promoted_path = str(promoted_evidence_path)
        promoted_evidence_record_count = len(promoted_records)
        processed_assets_modified = True

    kg_rebuild_summary: dict[str, Any] = {
        "status": "skipped",
        "reason": "rebuild_kg_disabled",
    }
    if rebuild_kg:
        from fire_agent_demo.control_planes.resource_refresh.kg_rebuild import rebuild_kg_from_chunks

        kg_input_path = promoted_evidence_path or evidence_chunks_path
        effective_approval_context = approval_context
        if processed_assets_modified and effective_approval_context is None:
            effective_approval_context = {
                "approved": True,
                "reviewer": "approved_static_manifest",
                "candidate_id": "approved_static_asset_batch",
                "approved_source_ids": sorted(selected_source_ids),
            }
        kg_rebuild_summary = rebuild_kg_from_chunks(
            chunks_path=kg_input_path,
            interim_dir=build_root / "4B_fire_kg_graphrag" / "kg_candidates",
            processed_dir=processed_4b_dir,
            promote=processed_assets_modified,
            approval_context=effective_approval_context,
        )

    manifest = {
        "stage": "approved_static_asset_build_v1",
        "generated_at": utc_now_iso(),
        "raw_root": str(raw_root),
        "build_root": str(build_root),
        "approved_only": approved_only,
        "approved_source_ids": sorted(selected_source_ids),
        "fallback_to_all_when_no_approved": fallback_to_all_when_no_approved,
        "fallback_used": fallback_used,
        "quality_report": quality_report,
        "clean_document_manifest_count": len(clean_document_manifest),
        "paths": {
            "documents_path": str(documents_path),
            "pages_path": str(pages_path),
            "chunks_path": str(chunks_path),
            "draft_evidence_chunks_path": str(evidence_chunks_path),
            "clean_text_dir": str(clean_text_dir),
            "promoted_evidence_chunks_path": promoted_path,
        },
        "promoted_evidence_record_count": promoted_evidence_record_count,
        "safety_boundary": {
            "processed_assets_modified": processed_assets_modified,
            "promote_to_processed_requested": promote_to_processed,
            "confirm_promote": confirm_promote,
            "actual_4b_evidence_chunks_written": processed_assets_modified,
            "actual_kg_triples_rebuilt": bool(
                kg_rebuild_summary.get("processed_assets_modified")
            ),
            "actual_graphrag_index_rebuilt": False,
            "actual_4a_rules_rebuilt": False,
            "actual_4c_dynamic_tools_modified": False,
        },
        "kg_rebuild_summary": kg_rebuild_summary,
        "next_stage": (
            "run_04_kg_graphrag_evidence_or_layer3_online_pipeline"
            if processed_assets_modified
            else "human_approval_required_before_processed_promotion"
        ),
    }
    write_json(manifest_path, manifest)

    return manifest
