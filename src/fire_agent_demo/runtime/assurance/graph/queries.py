"""Cycle-safe structural queries over ACTAH snapshots."""

from __future__ import annotations

from datetime import datetime
from typing import Iterable

from .enums import ACTAHNodeType, ACTAHRelationType, AssuranceStatus, LogicalOperator
from .graph import ACTAHGraph
from .hyperedge import ACTAHHyperedge
from .node import ACTAHNode
from .semantics import is_expired


def _by_source(
    graph: ACTAHGraph, source_id: str, node_type: ACTAHNodeType
) -> ACTAHNode | None:
    return next(
        (
            item
            for item in graph.nodes
            if item.node_type is node_type and item.canonical_source_id == source_id
        ),
        None,
    )


def get_action_dependencies(graph: ACTAHGraph, action_id: str) -> tuple[ACTAHNode, ...]:
    node = _by_source(graph, action_id, ACTAHNodeType.ACTION)
    return () if node is None else graph.dependencies_of(node.node_id)


def get_plan_step_dependencies(
    graph: ACTAHGraph, plan_step_id: str
) -> tuple[ACTAHNode, ...]:
    node = _by_source(graph, plan_step_id, ACTAHNodeType.PLAN_STEP)
    return () if node is None else graph.dependencies_of(node.node_id)


def get_certificate_dependencies(
    graph: ACTAHGraph, certificate_id: str
) -> tuple[ACTAHNode, ...]:
    node = _by_source(graph, certificate_id, ACTAHNodeType.ASSURANCE_CERTIFICATE)
    return () if node is None else graph.dependencies_of(node.node_id)


def get_supporting_paths(
    graph: ACTAHGraph,
    target_id: str,
    *,
    max_depth: int = 12,
) -> tuple[tuple[str, ...], ...]:
    if max_depth < 1:
        return ()
    allowed = {
        ACTAHRelationType.SUPPORTS,
        ACTAHRelationType.SATISFIES,
        ACTAHRelationType.REQUIRES,
        ACTAHRelationType.CONFIRMS,
        ACTAHRelationType.ENABLES,
    }
    paths: set[tuple[str, ...]] = set()
    queue: list[tuple[str, tuple[str, ...]]] = [(target_id, (target_id,))]
    while queue:
        current, path = queue.pop(0)
        if len(path) > max_depth:
            continue
        incoming = [
            item for item in graph.incoming(current) if item.relation_type in allowed
        ]
        if not incoming and len(path) > 1:
            paths.add(tuple(reversed(path)))
        for edge in incoming:
            for source in edge.source_node_ids:
                if source in path:
                    continue
                queue.append((source, (*path, source)))
    return tuple(sorted(paths))


def get_blocking_edges(graph: ACTAHGraph, target_id: str) -> tuple[ACTAHHyperedge, ...]:
    return tuple(
        item
        for item in graph.incoming(target_id)
        if item.relation_type
        in {ACTAHRelationType.BLOCKS, ACTAHRelationType.CONTRADICTS}
    )


def get_logical_groups(graph: ACTAHGraph, target_id: str) -> tuple[ACTAHHyperedge, ...]:
    return tuple(
        item
        for item in graph.incoming(target_id)
        if item.logical_operator is not LogicalOperator.NONE
    )


def get_nodes_by_status(
    graph: ACTAHGraph, status: AssuranceStatus | str
) -> tuple[ACTAHNode, ...]:
    target = AssuranceStatus(status)
    return tuple(item for item in graph.nodes if item.status is target)


def get_expired_objects(
    graph: ACTAHGraph, at_time: datetime | str
) -> tuple[object, ...]:
    return tuple(
        sorted(
            [
                item
                for item in (*graph.nodes, *graph.hyperedges)
                if is_expired(item, at_time)
            ],
            key=lambda item: getattr(
                item, "node_id", getattr(item, "hyperedge_id", "")
            ),
        )
    )


def get_conflicted_objects(graph: ACTAHGraph) -> tuple[object, ...]:
    return tuple(
        item
        for item in (*graph.nodes, *graph.hyperedges)
        if item.status is AssuranceStatus.CONFLICTED
    )


def get_unknown_hard_dependencies(graph: ACTAHGraph) -> tuple[object, ...]:
    return tuple(
        item
        for item in (*graph.nodes, *graph.hyperedges)
        if item.is_hard and item.status is AssuranceStatus.UNKNOWN
    )


def get_plan_dependency_subgraph(
    graph: ACTAHGraph, plan_step_ids: Iterable[str]
) -> ACTAHGraph:
    selected: set[str] = set()
    queue: list[str] = []
    for source_id in plan_step_ids:
        node = _by_source(graph, source_id, ACTAHNodeType.PLAN_STEP)
        if node:
            queue.append(node.node_id)
    while queue:
        current = queue.pop(0)
        if current in selected:
            continue
        selected.add(current)
        for dependency in graph.dependencies_of(current):
            if dependency.node_id not in selected:
                queue.append(dependency.node_id)
    return graph.subgraph(selected)


__all__ = [
    "get_action_dependencies",
    "get_blocking_edges",
    "get_certificate_dependencies",
    "get_conflicted_objects",
    "get_expired_objects",
    "get_logical_groups",
    "get_nodes_by_status",
    "get_plan_dependency_subgraph",
    "get_plan_step_dependencies",
    "get_supporting_paths",
    "get_unknown_hard_dependencies",
]
