"""Explicit StateEvent-to-ACTAH projection."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from ...contracts import PlanVersion, StateEvent
from ..enums import ACTAHNodeType, ACTAHRelationType, AssuranceStatus, LogicalOperator
from ..hyperedge import ACTAHHyperedge, stable_hyperedge_id
from ..node import ACTAHNode
from .common import node_from_source, payload_for, provenance_from_record


def event_node(event: StateEvent, plan: PlanVersion, *, compiled_at: str) -> ACTAHNode:
    status = (
        AssuranceStatus.CONFLICTED
        if "CONFLICT" in event.event_type.upper()
        else AssuranceStatus.VALID
    )
    return node_from_source(
        node_type=ACTAHNodeType.EVENT,
        canonical_source_id=event.event_id,
        scene_id=plan.scene_id,
        incident_id=plan.incident_id,
        plan_id=plan.plan_id,
        plan_version_id=plan.plan_version_id,
        status=status,
        is_hard=False,
        criticality=None,
        confidence=event.confidence,
        authority_source=event.source,
        valid_from=event.observed_at,
        valid_until=None,
        observed_at=event.observed_at,
        issued_at=None,
        revoked_at=None,
        source_version=event.source_version,
        snapshot_id=event.related_snapshot_id,
        provenance=provenance_from_record(
            event,
            source_contract_type="StateEvent",
            source_record_id=event.event_id,
            source_file_or_repository="StateEventRepository",
            compiled_at=compiled_at,
        ),
        payload=payload_for(
            ACTAHNodeType.EVENT,
            event_id=event.event_id,
            event_type=event.event_type,
            entity_id=event.entity_id,
            previous_state=event.previous_state,
            new_state=event.new_state,
        ),
    )


def explicit_event_invalidation_edges(
    event: StateEvent,
    event_graph_node: ACTAHNode,
    source_nodes: Mapping[str, ACTAHNode],
    *,
    compiled_at: str,
) -> tuple[ACTAHHyperedge, ...]:
    """Map only source-declared invalidation targets; never infer them."""
    raw_targets = event.payload.get("invalidates")
    if not isinstance(raw_targets, Sequence) or isinstance(raw_targets, (str, bytes)):
        return ()
    edges = []
    for raw_target in raw_targets:
        target = source_nodes.get(str(raw_target))
        if target is None:
            continue
        records = (event.event_id,)
        edge_id = stable_hyperedge_id(
            (event_graph_node.node_id,),
            (target.node_id,),
            ACTAHRelationType.INVALIDATES,
            LogicalOperator.NONE,
            None,
            records,
        )
        edges.append(
            ACTAHHyperedge(
                hyperedge_id=edge_id,
                source_node_ids=(event_graph_node.node_id,),
                target_node_ids=(target.node_id,),
                relation_type=ACTAHRelationType.INVALIDATES,
                logical_operator=LogicalOperator.NONE,
                logical_group_id=None,
                threshold_spec=None,
                is_hard=True,
                criticality="HIGH",
                confidence=event.confidence,
                authority_level=event_graph_node.authority_level.value
                if event_graph_node.authority_level
                else None,
                valid_from=event.observed_at,
                valid_until=None,
                source_version=event.source_version,
                snapshot_id=event.related_snapshot_id,
                order_semantics="UNORDERED",
                provenance=provenance_from_record(
                    event,
                    source_contract_type="StateEvent",
                    source_record_id=event.event_id,
                    source_file_or_repository="StateEventRepository",
                    compiled_at=compiled_at,
                ),
                source_record_ids=records,
                status=event_graph_node.status,
            )
        )
    return tuple(edges)


__all__ = ["event_node", "explicit_event_invalidation_edges"]
