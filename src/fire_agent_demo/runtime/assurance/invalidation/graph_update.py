"""Create a new immutable ACTAH snapshot for one propagation result."""

from __future__ import annotations

from dataclasses import replace
from typing import Mapping, Sequence

from ..contracts.common import stable_hash, utc_iso
from ..graph import (
    ACTAHGraph,
    ACTAHHyperedge,
    ACTAHNodeType,
    ACTAHRelationType,
    AssuranceStatus,
    GraphCompletenessStatus,
    LogicalOperator,
)
from ..graph.adapters.common import (
    node_from_source,
    payload_for,
    provenance_from_record,
)
from ..graph.hyperedge import stable_hyperedge_id
from ..graph.semantics import authority_for_source, relation_is_compatible
from .contracts import AssuranceChangeEvent


def build_invalidated_graph(
    *,
    graph: ACTAHGraph,
    event: AssuranceChangeEvent,
    node_statuses: Mapping[str, str],
    edge_statuses: Mapping[str, str],
    revoked_certificate_ids: Sequence[str],
    recheck_certificate_ids: Sequence[str],
    direct_node_ids: Sequence[str],
    created_at: str,
    release_after: bool,
) -> ACTAHGraph:
    timestamp = utc_iso(created_at)
    revoked = set(revoked_certificate_ids)
    recheck = set(recheck_certificate_ids)
    nodes = []
    for node in graph.nodes:
        status = AssuranceStatus(node_statuses.get(node.node_id, node.status.value))
        payload = dict(node.payload)
        revoked_at = node.revoked_at
        if (
            node.node_type is ACTAHNodeType.ASSURANCE_CERTIFICATE
            and node.canonical_source_id in revoked
        ):
            status = AssuranceStatus.INVALID
            revoked_at = timestamp
            payload["verification_status"] = "REVOKED"
            payload["release_eligibility"] = "WITHHELD"
        elif (
            node.node_type is ACTAHNodeType.ASSURANCE_CERTIFICATE
            and node.canonical_source_id in recheck
        ):
            status = AssuranceStatus.UNKNOWN
            payload["release_eligibility"] = "NOT_ELIGIBLE"
        nodes.append(
            replace(node, status=status, revoked_at=revoked_at, payload=payload)
        )
    event_node = node_from_source(
        node_type=ACTAHNodeType.EVENT,
        canonical_source_id=event.event_id,
        scene_id=event.scene_id,
        incident_id=event.incident_id,
        plan_id=event.plan_id or graph.plan_id,
        plan_version_id=event.plan_version_id or graph.plan_version_id,
        status=AssuranceStatus.VALID,
        is_hard=event.event_type == "HARD_BLOCK_ACTIVATED",
        criticality="CRITICAL"
        if event.event_type == "HARD_BLOCK_ACTIVATED"
        else "HIGH",
        confidence=event.confidence,
        authority_source=event.authority_level,
        valid_from=event.effective_at,
        valid_until=None,
        observed_at=event.observed_at,
        issued_at=event.received_at,
        revoked_at=None,
        source_version=event.subject_version_after or event.subject_version_before,
        snapshot_id=event.snapshot_id_after or event.snapshot_id_before,
        provenance=provenance_from_record(
            event,
            source_contract_type="AssuranceChangeEvent",
            source_record_id=event.event_id,
            source_file_or_repository="InvalidationRunRepository",
            compiled_at=timestamp,
            related_record_ids=(event.subject_id,),
        ),
        payload=payload_for(
            ACTAHNodeType.EVENT,
            event_id=event.event_id,
            event_type=event.event_type,
            subject_type=event.subject_type,
            subject_id=event.subject_id,
            effective_at=event.effective_at,
        ),
    )
    node_map = {item.node_id: item for item in nodes}
    node_map[event_node.node_id] = event_node
    edges = [
        replace(
            edge,
            status=AssuranceStatus(
                edge_statuses.get(edge.hyperedge_id, edge.status.value)
            ),
        )
        for edge in graph.hyperedges
    ]
    for target_id in sorted(set(direct_node_ids)):
        target = node_map.get(target_id)
        if target is None or not relation_is_compatible(
            ACTAHRelationType.INVALIDATES, event_node.node_type, target.node_type
        ):
            continue
        records = (event.event_id,)
        edges.append(
            ACTAHHyperedge(
                hyperedge_id=stable_hyperedge_id(
                    (event_node.node_id,),
                    (target_id,),
                    ACTAHRelationType.INVALIDATES,
                    LogicalOperator.NONE,
                    None,
                    records,
                ),
                source_node_ids=(event_node.node_id,),
                target_node_ids=(target_id,),
                relation_type=ACTAHRelationType.INVALIDATES,
                logical_operator=LogicalOperator.NONE,
                logical_group_id=None,
                threshold_spec=None,
                is_hard=True,
                criticality="CRITICAL",
                confidence=event.confidence,
                authority_level=authority_for_source(
                    event.authority_level, ACTAHNodeType.EVENT
                ),
                valid_from=event.effective_at,
                valid_until=None,
                source_version=event.subject_version_after
                or event.subject_version_before,
                snapshot_id=event.snapshot_id_after or event.snapshot_id_before,
                order_semantics="UNORDERED",
                provenance=event_node.provenance,
                source_record_ids=records,
                status=AssuranceStatus.VALID,
            )
        )
    semantic_change = {
        "before": graph.fingerprint(),
        "event": event.event_hash(),
        "node_statuses": dict(sorted(node_statuses.items())),
        "edge_statuses": dict(sorted(edge_statuses.items())),
        "revoked": sorted(revoked),
        "recheck": sorted(recheck),
        "release_after": release_after,
    }
    source_bundle_hash = stable_hash(semantic_change)
    graph_id = f"ACTAH_GRAPH_{stable_hash({'plan_version_id': graph.plan_version_id, 'source_bundle_hash': source_bundle_hash})[:24].upper()}"
    incomplete = (
        not release_after
        or any(value != "VALID" for value in node_statuses.values())
        or any(value != "VALID" for value in edge_statuses.values())
    )
    warnings = tuple(
        sorted(
            set(
                (
                    *graph.completeness.warnings,
                    f"invalidation_event:{event.event_id}",
                )
            )
        )
    )
    result = replace(
        graph,
        graph_id=graph_id,
        nodes=tuple(sorted(node_map.values(), key=lambda item: item.node_id)),
        hyperedges=tuple(
            sorted(
                {item.hyperedge_id: item for item in edges}.values(),
                key=lambda item: item.hyperedge_id,
            )
        ),
        graph_completeness_status=(
            GraphCompletenessStatus.INCOMPLETE
            if incomplete
            else graph.graph_completeness_status
        ),
        completeness=replace(graph.completeness, warnings=warnings),
        created_at=timestamp,
        source_bundle_hash=source_bundle_hash,
    )
    return result


__all__ = ["build_invalidated_graph"]
