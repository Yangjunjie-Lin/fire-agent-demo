"""Typed, bounded evidence graph and deterministic personalized ranking."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

NODE_TYPES = frozenset({
    "IncidentFact", "Rule", "EvidenceChunk", "KGEntity", "DynamicState",
    "Action", "Precondition", "Constraint", "Confirmation", "RiskSignal",
    "SourceDocument",
    # Retained compatibility types used by the existing retrieval projection.
    "IncidentEntity", "Hazard", "BuildingType", "Equipment",
})
EDGE_TYPES = frozenset({
    "supports", "contradicts", "requires", "satisfies", "violates",
    "derived_from", "governed_by", "applicable_to", "blocks", "confirms",
    "supersedes", "mentions", "indicates",
    # Retained compatibility relations. They are never treated as positive
    # action proof without an action/precondition endpoint.
    "prohibits", "depends_on", "observed_at", "sourced_from", "applies_to",
    "exception_to", "requires_confirmation",
})

MAX_ENTITY_NEIGHBORS = 12
MAX_PROOF_PATH_EDGES = 4
POSITIVE_PROOF_EDGES = frozenset({
    "supports", "satisfies", "governed_by", "applicable_to", "mentions",
    "indicates", "requires", "confirms", "derived_from",
})
NEGATIVE_PROOF_EDGES = frozenset({
    "contradicts", "violates", "blocks", "prohibits", "exception_to",
})

# These rules are intentionally explicit for action-centered graphs. Legacy
# retrieval projections may use compatibility types, but cannot become an
# action proof unless their complete path satisfies this schema.
EDGE_ENDPOINT_RULES: dict[str, tuple[frozenset[str], frozenset[str]]] = {
    "supports": (
        frozenset({"IncidentFact", "Rule", "EvidenceChunk", "KGEntity"}),
        frozenset({"EvidenceChunk", "Precondition", "Action"}),
    ),
    "contradicts": (
        frozenset({"IncidentFact", "Rule", "EvidenceChunk", "KGEntity", "DynamicState"}),
        frozenset({"Rule", "EvidenceChunk", "Precondition", "Action"}),
    ),
    "requires": (
        frozenset({"Precondition", "Constraint", "DynamicState", "RiskSignal", "Action"}),
        frozenset({"Precondition", "Confirmation", "Action"}),
    ),
    "satisfies": (
        frozenset({"DynamicState", "EvidenceChunk", "Rule"}),
        frozenset({"Precondition", "Action"}),
    ),
    "violates": (
        frozenset({"DynamicState", "EvidenceChunk", "Rule", "Constraint"}),
        frozenset({"Precondition", "Action"}),
    ),
    "derived_from": (
        frozenset({"Rule", "EvidenceChunk", "KGEntity", "DynamicState"}),
        frozenset({"EvidenceChunk", "SourceDocument"}),
    ),
    "governed_by": (
        frozenset({"Action", "Precondition", "EvidenceChunk", "Rule"}),
        frozenset({"Rule", "Constraint"}),
    ),
    "applicable_to": (
        frozenset({"Rule", "Constraint"}),
        frozenset({"KGEntity", "Precondition", "Action"}),
    ),
    "blocks": (frozenset({"Constraint"}), frozenset({"Action", "Precondition"})),
    "confirms": (frozenset({"Confirmation"}), frozenset({"Action", "Precondition"})),
    "supersedes": (
        frozenset({"Rule", "EvidenceChunk", "DynamicState"}),
        frozenset({"Rule", "EvidenceChunk", "DynamicState"}),
    ),
    "mentions": (
        frozenset({"IncidentFact", "Rule", "EvidenceChunk", "KGEntity", "DynamicState"}),
        frozenset({"Rule", "EvidenceChunk", "KGEntity", "DynamicState", "Action"}),
    ),
    "indicates": (
        frozenset({"IncidentFact", "DynamicState", "RiskSignal"}),
        frozenset({"Rule", "EvidenceChunk", "KGEntity", "DynamicState", "Constraint"}),
    ),
    "prohibits": (frozenset({"Rule", "Constraint"}), frozenset({"Action", "Precondition"})),
    "depends_on": (
        frozenset({"Action", "Precondition", "KGEntity"}),
        frozenset({"Action", "Precondition", "KGEntity", "DynamicState"}),
    ),
    "observed_at": (frozenset({"DynamicState"}), frozenset({"IncidentFact"})),
    "sourced_from": (
        frozenset({"Rule", "EvidenceChunk", "DynamicState"}),
        frozenset({"SourceDocument"}),
    ),
    "applies_to": (
        frozenset({"Rule", "Constraint"}),
        frozenset({"Action", "Precondition", "KGEntity"}),
    ),
    "exception_to": (frozenset({"Rule", "Constraint"}), frozenset({"Rule", "Constraint", "Action"})),
    "requires_confirmation": (
        frozenset({"Constraint", "DynamicState", "RiskSignal", "Action"}),
        frozenset({"Confirmation"}),
    ),
}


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


def _graph_payload(graph: TypedEvidenceGraph | dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    if isinstance(graph, TypedEvidenceGraph):
        nodes = [
            {"node_id": item.node_id, "node_type": item.node_type, **item.attributes}
            for item in graph.nodes.values()
        ]
        edges = [
            {
                "edge_id": item.edge_id,
                "source_id": item.source_id,
                "target_id": item.target_id,
                "edge_type": item.edge_type,
                "supporting_chunk_ids": list(item.supporting_chunk_ids),
            }
            for item in graph.edges.values()
        ]
        return nodes, edges, []
    return (
        [dict(item) for item in graph.get("graph_nodes", []) if isinstance(item, dict)],
        [dict(item) for item in graph.get("graph_edges", []) if isinstance(item, dict)],
        [dict(item) for item in graph.get("graph_paths", []) if isinstance(item, dict)],
    )


def validate_typed_graph_schema(graph: TypedEvidenceGraph | dict[str, Any]) -> list[str]:
    """Return deterministic schema/proof errors for an action-centered graph."""
    nodes, edges, paths = _graph_payload(graph)
    errors: list[str] = []
    node_lookup: dict[str, dict[str, Any]] = {}
    for node in nodes:
        node_id = str(node.get("node_id") or "")
        node_type = str(node.get("node_type") or "")
        if not node_id:
            errors.append("node_missing_id")
            continue
        if node_id in node_lookup:
            errors.append(f"duplicate_node:{node_id}")
        node_lookup[node_id] = node
        if node_type not in NODE_TYPES:
            errors.append(f"invalid_node_type:{node_id}:{node_type}")

    edge_lookup: dict[str, dict[str, Any]] = {}
    degree = {node_id: 0 for node_id in node_lookup}
    evidence_ids = {
        node_id for node_id, node in node_lookup.items()
        if node.get("node_type") == "EvidenceChunk"
    }
    for edge in edges:
        edge_id = str(edge.get("edge_id") or "")
        source_id = str(edge.get("source_id") or "")
        target_id = str(edge.get("target_id") or "")
        edge_type = str(edge.get("edge_type") or "")
        if not edge_id:
            errors.append("edge_missing_id")
            continue
        if edge_id in edge_lookup:
            errors.append(f"duplicate_edge:{edge_id}")
        edge_lookup[edge_id] = edge
        if source_id not in node_lookup or target_id not in node_lookup:
            errors.append(f"edge_endpoint_missing:{edge_id}")
            continue
        degree[source_id] += 1
        degree[target_id] += 1
        if edge_type not in EDGE_TYPES:
            errors.append(f"invalid_edge_type:{edge_id}:{edge_type}")
            continue
        allowed = EDGE_ENDPOINT_RULES.get(edge_type)
        source_type = str(node_lookup[source_id].get("node_type"))
        target_type = str(node_lookup[target_id].get("node_type"))
        if allowed and (source_type not in allowed[0] or target_type not in allowed[1]):
            errors.append(f"invalid_edge_endpoints:{edge_id}:{source_type}:{edge_type}:{target_type}")
        for chunk_id in edge.get("supporting_chunk_ids", []) or []:
            if str(chunk_id) not in evidence_ids:
                errors.append(f"missing_supporting_chunk:{edge_id}:{chunk_id}")

    for node_id, count in degree.items():
        if count == 0:
            errors.append(f"orphan_node:{node_id}")
    for node_id, node in node_lookup.items():
        if node.get("node_type") == "KGEntity" and count_entity_neighbors(node_id, edges) > MAX_ENTITY_NEIGHBORS:
            errors.append(f"generic_hub_degree_exceeded:{node_id}")

    for path in paths:
        path_id = str(path.get("graph_path_id") or "")
        node_ids = [str(item) for item in path.get("node_ids", [])]
        edge_ids = [str(item) for item in path.get("edge_ids", [])]
        edge_types = [str(item) for item in path.get("edge_types", [])]
        if not path_id:
            errors.append("path_missing_id")
            continue
        if len(node_ids) != len(edge_ids) + 1 or not edge_ids:
            errors.append(f"broken_path:{path_id}")
            continue
        if len(edge_ids) > MAX_PROOF_PATH_EDGES:
            errors.append(f"path_too_long:{path_id}")
        continuity_ok = True
        actual_types: list[str] = []
        for index, edge_id in enumerate(edge_ids):
            edge = edge_lookup.get(edge_id)
            if not edge:
                errors.append(f"path_unknown_edge:{path_id}:{edge_id}")
                continuity_ok = False
                continue
            actual_types.append(str(edge.get("edge_type") or ""))
            if str(edge.get("source_id")) != node_ids[index] or str(edge.get("target_id")) != node_ids[index + 1]:
                continuity_ok = False
        if not continuity_ok:
            errors.append(f"path_not_continuous:{path_id}")
        if edge_types and edge_types != actual_types:
            errors.append(f"path_edge_type_mismatch:{path_id}")
        endpoint = node_lookup.get(node_ids[-1], {})
        endpoint_type = endpoint.get("node_type")
        action_id = str(path.get("action_id") or "")
        if endpoint_type not in {"Action", "Precondition"}:
            errors.append(f"invalid_proof_endpoint:{path_id}")
        elif str(endpoint.get("action_id") or "") != action_id:
            errors.append(f"proof_targets_other_action:{path_id}")
        positive = path.get("path_status") in {"verified", "partial"}
        if positive and any(item in NEGATIVE_PROOF_EDGES for item in actual_types):
            errors.append(f"negative_edge_in_positive_proof:{path_id}")
        if positive and any(node_lookup.get(item, {}).get("node_type") == "Constraint" for item in node_ids):
            errors.append(f"constraint_in_positive_proof:{path_id}")
        if positive:
            for node_id in node_ids:
                node = node_lookup.get(node_id, {})
                if node.get("node_type") == "Confirmation" and node.get("completed") is not True:
                    errors.append(f"unconfirmed_confirmation_in_proof:{path_id}:{node_id}")
                if node.get("node_type") == "KGEntity" and node.get("generic_hub") is True:
                    errors.append(f"generic_hub_in_positive_proof:{path_id}:{node_id}")
    return sorted(set(errors))


def count_entity_neighbors(node_id: str, edges: list[dict[str, Any]]) -> int:
    return len({
        str(edge.get("target_id")) if str(edge.get("source_id")) == node_id else str(edge.get("source_id"))
        for edge in edges
        if str(edge.get("source_id")) == node_id or str(edge.get("target_id")) == node_id
    })


__all__ = [
    "EDGE_ENDPOINT_RULES", "EDGE_TYPES", "MAX_ENTITY_NEIGHBORS",
    "MAX_PROOF_PATH_EDGES", "NEGATIVE_PROOF_EDGES", "NODE_TYPES",
    "POSITIVE_PROOF_EDGES", "TypedEvidenceGraph", "validate_typed_graph_schema",
]
