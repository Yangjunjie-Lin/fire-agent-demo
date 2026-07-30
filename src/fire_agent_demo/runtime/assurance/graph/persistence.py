"""Persistence facade reusing the canonical assurance repository."""

from __future__ import annotations

from ..storage.repositories import ACTAHGraphSnapshotRepository
from .graph import ACTAHGraph


def persist_graph_snapshot(
    repository: ACTAHGraphSnapshotRepository, graph: ACTAHGraph
) -> ACTAHGraph:
    return repository.create(graph)


def read_graph_snapshot(
    repository: ACTAHGraphSnapshotRepository, graph_id: str
) -> ACTAHGraph | None:
    return repository.get(graph_id)


__all__ = ["persist_graph_snapshot", "read_graph_snapshot"]
