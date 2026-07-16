"""Four-level extractive hierarchy with immutable leaf lineage."""

from __future__ import annotations

import hashlib
from collections import defaultdict
from typing import Any


def _id(level: int, group: str, leaves: list[str]) -> str:
    return "SUMMARY_" + hashlib.sha256(f"{level}|{group}|{'|'.join(leaves)}".encode()).hexdigest()[:16].upper()


def _text(item: dict[str, Any]) -> str:
    return str(item.get("text") or item.get("_chunk_text") or item.get("content") or "")


def _leaf_id(item: dict[str, Any]) -> str:
    return str(item.get("chunk_id") or item.get("_chunk_id") or item.get("id") or "")


def build_hierarchy(chunks: list[dict[str, Any]], *, max_summary_chars: int = 600) -> list[dict[str, Any]]:
    nodes: list[dict[str, Any]] = []
    documents: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for chunk in chunks:
        leaf_id = _leaf_id(chunk)
        if not leaf_id:
            continue
        document_id = str(chunk.get("source_id") or chunk.get("source_group") or "unknown")
        documents[document_id].append(chunk)
        nodes.append({
            "summary_node_id": leaf_id, "level": 0, "document_id": document_id,
            "summary": _text(chunk)[:max_summary_chars], "leaf_chunk_ids": [leaf_id],
            "summary_method": "source_leaf", "new_fact_generation_allowed": False,
        })

    for document_id, leaves in sorted(documents.items()):
        sections: dict[str, list[dict[str, Any]]] = defaultdict(list)
        topics: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for item in leaves:
            section = str(item.get("section") or item.get("page_start") or "default")
            topic_values = item.get("topics") or [item.get("source_type") or "general"]
            sections[section].append(item)
            for topic in topic_values:
                topics[str(topic)].append(item)
        for group, members in sorted(sections.items()):
            leaf_ids = [_leaf_id(item) for item in members]
            nodes.append({
                "summary_node_id": _id(1, f"{document_id}:{group}", leaf_ids), "level": 1,
                "document_id": document_id, "summary": " ".join(_text(item)[:180] for item in members)[:max_summary_chars],
                "leaf_chunk_ids": leaf_ids, "summary_method": "deterministic_section_extractive",
                "new_fact_generation_allowed": False,
            })
        for group, members in sorted(topics.items()):
            leaf_ids = list(dict.fromkeys(_leaf_id(item) for item in members))
            nodes.append({
                "summary_node_id": _id(2, f"{document_id}:{group}", leaf_ids), "level": 2,
                "document_id": document_id, "summary": " ".join(_text(item)[:180] for item in members)[:max_summary_chars],
                "leaf_chunk_ids": leaf_ids, "summary_method": "deterministic_topic_extractive",
                "new_fact_generation_allowed": False,
            })
        leaf_ids = [_leaf_id(item) for item in leaves]
        nodes.append({
            "summary_node_id": _id(3, document_id, leaf_ids), "level": 3,
            "document_id": document_id, "summary": " ".join(_text(item)[:200] for item in leaves)[:max_summary_chars],
            "leaf_chunk_ids": leaf_ids, "summary_method": "deterministic_document_extractive",
            "new_fact_generation_allowed": False,
        })
    return nodes


__all__ = ["build_hierarchy"]
