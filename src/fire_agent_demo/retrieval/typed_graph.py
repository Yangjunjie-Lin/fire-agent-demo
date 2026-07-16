"""Typed, bounded evidence graph and deterministic personalized ranking."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

NODE_TYPES = frozenset({
    "IncidentFact", "Rule", "EvidenceChunk", "KGEntity", "DynamicState",
    "Action", "Precondition", "Constraint", "Confirmation", "SourceDocument",
    # Retained compatibility types used by the existing retrieval projection.
    "IncidentEntity", "Hazard", "BuildingType", "Equipment",
})
EDGE_TYPES = frozenset({
    "supports", "contradicts", "requires", "satisfies", "violates",
    "derived_from", "governed_by", "applicable_to", "blocks", "confirms",
    "supersedes", "mentions",
    # Retained compatibility relations. They are never treated as positive
    # action proof without an action/precondition endpoint.
    "prohibits", "depends_on", "observed_at", "sourced_from", "applies_to",
    "exception_to", "requires_confirmation",
})


def _id(prefix: str, payload: Any) -> str:
    return f"{prefix}_{hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()[:16].upper()}"


@dataclass(frozen=True)
class GraphNode:
    node_id: str
    node_type: str
    attributes: dict[str, Any]


@dataclass(frozen=True)
class GraphEdge:
    edge_id: str
    source_id: str
    target_id: str
    edge_type: str
    confidence: float = 1.0
    supporting_chunk_ids: tuple[str, ...] = ()


class TypedEvidenceGraph:
    def __init__(self) -> None:
        self.nodes: dict[str, GraphNode] = {}
        self.edges: dict[str, GraphEdge] = {}
        self.adjacency: dict[str, list[str]] = defaultdict(list)

    def add_node(self, node_id: str, node_type: str, **attributes: Any) -> None:
        if node_type not in NODE_TYPES:
            raise ValueError(f"unsupported graph node type: {node_type}")
        self.nodes[node_id] = GraphNode(node_id, node_type, attributes)

    def add_edge(self, source_id: str, target_id: str, edge_type: str, *, confidence: float = 1.0, supporting_chunk_ids: list[str] | None = None) -> str:
        if edge_type not in EDGE_TYPES:
            raise ValueError(f"unsupported graph edge type: {edge_type}")
        if source_id not in self.nodes or target_id not in self.nodes:
            raise ValueError("graph edge endpoint missing")
        edge_id = _id("EDGE", [source_id, target_id, edge_type, supporting_chunk_ids or []])
        self.edges[edge_id] = GraphEdge(edge_id, source_id, target_id, edge_type, max(0.0, min(1.0, confidence)), tuple(supporting_chunk_ids or ()))
        self.adjacency[source_id].append(edge_id)
        return edge_id

    def expand(self, seed_ids: list[str], *, max_hops: int = 2, max_neighbors: int = 20, max_paths: int = 100) -> list[dict[str, Any]]:
        paths: list[dict[str, Any]] = []
        queue = [(seed, [seed], [], 1.0, []) for seed in seed_ids if seed in self.nodes]
        seen = set()
        while queue and len(paths) < max_paths:
            current, node_ids, edge_ids, confidence, chunks = queue.pop(0)
            if edge_ids:
                key = (tuple(node_ids), tuple(edge_ids))
                if key in seen:
                    continue
                seen.add(key)
                paths.append({"graph_path_id": _id("PATH", key), "node_ids": node_ids, "edge_ids": edge_ids, "supporting_chunk_ids": sorted(set(chunks)), "path_score": round(confidence / len(edge_ids), 6), "path_confidence": round(confidence, 6), "reason": "bounded_typed_expansion"})
            if len(edge_ids) >= max_hops:
                continue
            neighbors = sorted(self.adjacency.get(current, []))[:max_neighbors]
            for edge_id in neighbors:
                edge = self.edges[edge_id]
                if edge.target_id in node_ids:
                    continue
                queue.append((edge.target_id, node_ids + [edge.target_id], edge_ids + [edge_id], confidence * edge.confidence, chunks + list(edge.supporting_chunk_ids)))
        return paths

    def personalized_rank(self, seed_ids: list[str], *, iterations: int = 20, damping: float = 0.85) -> dict[str, float]:
        if not self.nodes:
            return {}
        seeds = [seed for seed in seed_ids if seed in self.nodes]
        if not seeds:
            return {node_id: 0.0 for node_id in self.nodes}
        teleport = {node_id: (1 / len(seeds) if node_id in seeds else 0.0) for node_id in self.nodes}
        ranks = dict(teleport)
        for _ in range(iterations):
            updated = {node_id: (1 - damping) * teleport[node_id] for node_id in self.nodes}
            for node_id, rank in ranks.items():
                outgoing = self.adjacency.get(node_id, [])
                if not outgoing:
                    continue
                share = damping * rank / len(outgoing)
                for edge_id in outgoing:
                    updated[self.edges[edge_id].target_id] += share
            ranks = updated
        return {key: round(value, 8) for key, value in ranks.items()}

    def fingerprint(self) -> str:
        payload = {
            "node_type_schema": sorted(NODE_TYPES),
            "edge_type_schema": sorted(EDGE_TYPES),
            "nodes": [(item.node_id, item.node_type, item.attributes) for item in sorted(self.nodes.values(), key=lambda value: value.node_id)],
            "edges": [(item.edge_id, item.source_id, item.target_id, item.edge_type, item.confidence, item.supporting_chunk_ids) for item in sorted(self.edges.values(), key=lambda value: value.edge_id)],
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()
