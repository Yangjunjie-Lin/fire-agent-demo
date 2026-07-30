"""Canonical semantic fingerprint for ACTAH graphs."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from ..contracts.common import stable_hash
from .enums import LogicalOperator


_DISPLAY_FIELDS = frozenset(
    {"display_label", "label", "title", "rationale", "metadata"}
)


def _semantic_payload(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        key: deepcopy(value)
        for key, value in payload.items()
        if key not in _DISPLAY_FIELDS
    }


def actah_fingerprint_projection(graph: Any) -> dict[str, Any]:
    nodes = []
    for node in sorted(graph.nodes, key=lambda item: item.node_id):
        nodes.append(
            {
                "node_id": node.node_id,
                "node_type": node.node_type.value,
                "canonical_source_id": node.canonical_source_id,
                "scene_id": node.scene_id,
                "incident_id": node.incident_id,
                "plan_id": node.plan_id,
                "plan_version_id": node.plan_version_id,
                "status": node.status.value,
                "is_hard": node.is_hard,
                "criticality": node.criticality,
                "confidence": node.confidence,
                "authority_level": node.authority_level.value
                if node.authority_level
                else None,
                "valid_from": node.valid_from,
                "valid_until": node.valid_until,
                "observed_at": node.observed_at,
                "issued_at": node.issued_at,
                "revoked_at": node.revoked_at,
                "source_version": node.source_version,
                "snapshot_id": node.snapshot_id,
                "provenance": node.provenance.semantic_dict(),
                "payload": _semantic_payload(node.payload),
                "schema_version": node.schema_version,
            }
        )
    edges = []
    for edge in graph.hyperedges:
        set_semantics = (
            edge.logical_operator
            in {
                LogicalOperator.AND,
                LogicalOperator.OR,
                LogicalOperator.THRESHOLD,
            }
            or edge.order_semantics == "UNORDERED"
        )
        edges.append(
            {
                "source_node_ids": sorted(edge.source_node_ids)
                if set_semantics
                else list(edge.source_node_ids),
                "target_node_ids": sorted(edge.target_node_ids)
                if set_semantics
                else list(edge.target_node_ids),
                "relation_type": edge.relation_type.value,
                "logical_operator": edge.logical_operator.value,
                "logical_group_id": edge.logical_group_id,
                "threshold_spec": edge.threshold_spec.to_dict()
                if edge.threshold_spec
                else None,
                "is_hard": edge.is_hard,
                "criticality": edge.criticality,
                "confidence": edge.confidence,
                "authority_level": edge.authority_level,
                "valid_from": edge.valid_from,
                "valid_until": edge.valid_until,
                "source_version": edge.source_version,
                "snapshot_id": edge.snapshot_id,
                "order_semantics": edge.order_semantics,
                "provenance": edge.provenance.semantic_dict(),
                "source_record_ids": sorted(edge.source_record_ids),
                "status": edge.status.value,
                "schema_version": edge.schema_version,
            }
        )
    edges.sort(key=stable_hash)
    return {
        "graph_id": graph.graph_id,
        "scene_id": graph.scene_id,
        "incident_id": graph.incident_id,
        "plan_id": graph.plan_id,
        "plan_version_id": graph.plan_version_id,
        "snapshot_id": graph.snapshot_id,
        "catalog_action_ids": sorted(graph.catalog_action_ids),
        "plan_version_lineage": sorted(
            [list(item) for item in graph.plan_version_lineage]
        ),
        "certificate_lineage": sorted(
            [list(item) for item in graph.certificate_lineage]
        ),
        "nodes": nodes,
        "hyperedges": edges,
        "schema_version": graph.schema_version,
        "graph_version": graph.graph_version,
        "source_bundle_hash": graph.source_bundle_hash,
        "graph_completeness_status": graph.graph_completeness_status.value,
        "completeness": graph.completeness.semantic_dict(),
        "real_world_execution_allowed": graph.real_world_execution_allowed,
    }


def compute_actah_fingerprint(graph: Any) -> str:
    return stable_hash(actah_fingerprint_projection(graph))


__all__ = ["actah_fingerprint_projection", "compute_actah_fingerprint"]
