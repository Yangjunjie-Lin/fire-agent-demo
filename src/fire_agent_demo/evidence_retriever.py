from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fire_agent_demo.rule_matcher import build_match_terms


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_EVIDENCE_DIR = REPO_ROOT / "data" / "processed" / "4B_fire_kg_graphrag"

EVIDENCE_FILE_CANDIDATES = (
    "evidence_chunks.jsonl",
    "chunks.jsonl",
    "kg_evidence_chunks.jsonl",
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


def find_evidence_file(evidence_dir: Path) -> Path | None:
    for filename in EVIDENCE_FILE_CANDIDATES:
        path = evidence_dir / filename
        if path.exists():
            return path

    return None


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
) -> list[dict[str, Any]]:
    evidence_dir = Path(evidence_dir)
    evidence_file = find_evidence_file(evidence_dir)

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


def score_evidence_chunk(
    search_text: str,
    match_terms: list[str],
) -> tuple[int, list[str]]:
    lowered_text = search_text.lower()

    matched_terms: list[str] = []

    for term in match_terms:
        term = term.strip()
        if not term:
            continue

        if term.lower() in lowered_text:
            matched_terms.append(term)

    score = len(set(matched_terms))

    return score, sorted(set(matched_terms))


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
) -> dict[str, Any]:
    match_terms = build_match_terms(structured_incident)
    chunks = load_evidence_chunks(evidence_dir)

    matches: list[dict[str, Any]] = []

    for chunk in chunks:
        score, matched_terms = score_evidence_chunk(
            chunk.get("_search_text", ""),
            match_terms,
        )

        if score <= 0:
            continue

        matches.append(
            {
                "chunk_id": chunk.get("_chunk_id"),
                "score": score,
                "matched_terms": matched_terms,
                "text": trim_text(chunk.get("_chunk_text", "")),
                "source_file": chunk.get("_source_file"),
                "source_id": chunk.get("source_id"),
                "source_group": chunk.get("source_group"),
                "source_type": chunk.get("source_type") or chunk.get("category"),
                "title": chunk.get("title"),
                "language": chunk.get("language"),
                "page_start": chunk.get("page_start"),
                "page_end": chunk.get("page_end"),
            }
        )

    matches.sort(
        key=lambda item: (
            item["score"],
            len(item["matched_terms"]),
        ),
        reverse=True,
    )

    return {
        "stage": "evidence_retriever_v1",
        "retriever_type": "keyword",
        "match_terms": match_terms,
        "loaded_chunk_count": len(chunks),
        "match_count": len(matches),
        "top_k": top_k,
        "matches": matches[:top_k],
    }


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