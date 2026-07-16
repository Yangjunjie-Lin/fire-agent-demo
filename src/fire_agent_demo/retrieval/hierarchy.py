"""Extractive hierarchy whose summaries retain leaf-chunk lineage."""

from __future__ import annotations

import hashlib
from collections import defaultdict
from typing import Any


def build_hierarchy(chunks: list[dict[str, Any]], *, max_summary_chars: int = 600) -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for chunk in chunks:
        groups[str(chunk.get("source_id") or chunk.get("source_group") or "unknown")].append(chunk)
    nodes = []
    for document_id, leaves in sorted(groups.items()):
        leaf_ids = [str(item.get("chunk_id") or item.get("_chunk_id") or "") for item in leaves]
        extract = " ".join(str(item.get("text") or item.get("_chunk_text") or "")[:200] for item in leaves)[:max_summary_chars]
        node_id = "SUMMARY_" + hashlib.sha256((document_id + "|" + "|".join(leaf_ids)).encode()).hexdigest()[:16].upper()
        nodes.append({"summary_node_id": node_id, "level": 3, "document_id": document_id, "summary": extract, "leaf_chunk_ids": leaf_ids, "summary_method": "deterministic_extractive", "new_fact_generation_allowed": False})
    return nodes
