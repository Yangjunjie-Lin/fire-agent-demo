"""Explicit bipartite proof projection for the ACTAH assurance hypergraph."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from ..contracts.common import stable_hash
from ..graph import ACTAHGraph, AssuranceStatus, is_temporally_valid


@dataclass(frozen=True, slots=True)
class ProjectionNode:
    projection_id: str
    kind: str
    source_id: str
    status: str
    operator: str | None = None
    threshold_k: int | None = None


@dataclass(frozen=True, slots=True)
class ProjectionArc:
    source_id: str
    target_id: str
    role: str


@dataclass(frozen=True, slots=True)
class AssuranceProofProjection:
    nodes: tuple[ProjectionNode, ...]
    arcs: tuple[ProjectionArc, ...]
    ignored_object_ids: tuple[str, ...]
    trace: tuple[str, ...]
    budget: dict[str, int]
    truncated: bool
    projection_hash: str


def build_assurance_proof_projection(
    graph: ACTAHGraph,
    *,
    at_time: Any | None = None,
    include_inactive: bool = True,
    max_projection_nodes: int = 100_000,
) -> AssuranceProofProjection:
    """Expand each hyperedge into a logic node, preserving its exact operator."""

    nodes: list[ProjectionNode] = []
    arcs: list[ProjectionArc] = []
    ignored: set[str] = set()
    for node in sorted(graph.nodes, key=lambda item: item.node_id):
        active = node.status is AssuranceStatus.VALID and (
            at_time is None or is_temporally_valid(node, at_time)
        )
        if not include_inactive and not active:
            ignored.add(node.node_id)
            continue
        nodes.append(
            ProjectionNode(
                projection_id=node.node_id,
                kind="OBJECT",
                source_id=node.node_id,
                status=node.status.value,
            )
        )
    present = {item.projection_id for item in nodes}
    for edge in sorted(graph.hyperedges, key=lambda item: item.hyperedge_id):
        active = edge.status is AssuranceStatus.VALID and (
            at_time is None or is_temporally_valid(edge, at_time)
        )
        if not include_inactive and not active:
            ignored.add(edge.hyperedge_id)
            continue
        logic_id = f"LOGIC::{edge.hyperedge_id}"
        nodes.append(
            ProjectionNode(
                projection_id=logic_id,
                kind="LOGIC",
                source_id=edge.hyperedge_id,
                status=edge.status.value,
                operator=edge.logical_operator.value,
                threshold_k=(
                    edge.threshold_spec.minimum_count
                    if edge.threshold_spec is not None
                    else None
                ),
            )
        )
        for source_id in sorted(edge.source_node_ids):
            if source_id in present:
                arcs.append(ProjectionArc(source_id, logic_id, "MEMBER"))
        for target_id in sorted(edge.target_node_ids):
            if target_id in present:
                arcs.append(ProjectionArc(logic_id, target_id, "CONCLUSION"))
    truncated = len(nodes) > max_projection_nodes
    if truncated:
        nodes = nodes[:max_projection_nodes]
        kept = {item.projection_id for item in nodes}
        arcs = [
            item for item in arcs if item.source_id in kept and item.target_id in kept
        ]
    core = {
        "nodes": [asdict(item) for item in nodes],
        "arcs": [asdict(item) for item in arcs],
        "ignored_object_ids": sorted(ignored),
        "budget": {"max_projection_nodes": max_projection_nodes},
        "truncated": truncated,
    }
    return AssuranceProofProjection(
        nodes=tuple(nodes),
        arcs=tuple(arcs),
        ignored_object_ids=tuple(sorted(ignored)),
        trace=(
            "EXPAND_HYPEREDGES_TO_LOGIC_NODES",
            "PRESERVE_OPERATOR_AND_THRESHOLD",
            "CANONICAL_SORT",
        ),
        budget=core["budget"],
        truncated=truncated,
        projection_hash=stable_hash(core),
    )


__all__ = [
    "AssuranceProofProjection",
    "ProjectionArc",
    "ProjectionNode",
    "build_assurance_proof_projection",
]
