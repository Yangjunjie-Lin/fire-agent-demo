"""Explicit PlanDependency-to-ACTAH node/hyperedge projection."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from ...contracts import PlanDependency, PlanVersion, StateSnapshot
from ..enums import ACTAHNodeType, ACTAHRelationType, AssuranceStatus, LogicalOperator
from ..hyperedge import ACTAHHyperedge, stable_hyperedge_id
from ..node import ACTAHNode
from .common import node_from_source, payload_for, provenance_from_record
from .state import state_payload_for_source


PLAN_SCOPE_ID = "PLAN_SCOPE"


def _source_type(
    dependency: PlanDependency, action_ids: set[str]
) -> tuple[ACTAHNodeType, str]:
    if dependency.dependency_type == "RULE":
        return ACTAHNodeType.RULE, dependency.dependency_source_id
    if dependency.dependency_type == "EVIDENCE":
        return ACTAHNodeType.EVIDENCE, dependency.dependency_source_id
    if dependency.dependency_type == "STATE":
        return ACTAHNodeType.DYNAMIC_STATE, dependency.dependency_source_id
    if dependency.dependency_type == "PRECONDITION":
        if (
            dependency.relation_type == "DEPENDS_ON"
            and dependency.dependency_source_id in action_ids
        ):
            return ACTAHNodeType.ACTION, dependency.dependency_source_id
        return ACTAHNodeType.PRECONDITION, dependency.dependency_source_id
    if dependency.dependency_type == "CONFIRMATION":
        return ACTAHNodeType.HUMAN_CONFIRMATION, dependency.dependency_source_id
    if dependency.dependency_type in {"RESOURCE", "AUTHORITY"}:
        return (
            ACTAHNodeType.RESOURCE_VERSION,
            f"{dependency.dependency_type}:{dependency.dependency_source_id}",
        )
    if dependency.dependency_type == "RELEASE_OBLIGATION":
        return ACTAHNodeType.RELEASE_OBLIGATION, dependency.dependency_source_id
    raise ValueError(f"unsupported dependency type: {dependency.dependency_type}")


@dataclass(frozen=True, slots=True)
class DependencyProjection:
    dependency: PlanDependency
    source_node: ACTAHNode
    target_node_id: str | None
    edge: ACTAHHyperedge | None


def project_plan_dependency(
    dependency: PlanDependency,
    plan: PlanVersion,
    *,
    snapshot: StateSnapshot | None,
    action_nodes: Mapping[str, ACTAHNode],
    certificate_nodes: Mapping[str, ACTAHNode],
    compiled_at: str,
) -> DependencyProjection:
    action_ids = set(action_nodes)
    source_type, source_id = _source_type(dependency, action_ids)
    source_payload: dict[str, Any] = {
        "dependency_type": dependency.dependency_type,
        "relation_type": dependency.relation_type,
        "logical_operator": dependency.logical_operator,
        "dependency_id": dependency.dependency_id,
        "source_record_hash": dependency.provenance.get("source_record_hash"),
    }
    if source_type is ACTAHNodeType.DYNAMIC_STATE:
        source_payload["state_projection"] = state_payload_for_source(
            snapshot, dependency.dependency_source_id
        )
    source_node = (
        action_nodes.get(source_id) if source_type is ACTAHNodeType.ACTION else None
    )
    if source_node is None:
        source_node = node_from_source(
            node_type=source_type,
            canonical_source_id=source_id,
            scene_id=plan.scene_id,
            incident_id=plan.incident_id,
            plan_id=plan.plan_id,
            plan_version_id=plan.plan_version_id,
            status=AssuranceStatus(dependency.current_status),
            is_hard=dependency.is_hard,
            criticality=dependency.criticality,
            confidence=dependency.confidence,
            authority_source=dependency.authority_level,
            valid_from=dependency.valid_from,
            valid_until=dependency.valid_until,
            observed_at=dependency.valid_from
            if source_type is ACTAHNodeType.DYNAMIC_STATE
            else None,
            issued_at=None,
            revoked_at=None,
            source_version=dependency.source_version,
            snapshot_id=dependency.snapshot_id
            or (
                snapshot.snapshot_id
                if snapshot and source_type is ACTAHNodeType.DYNAMIC_STATE
                else None
            ),
            provenance=provenance_from_record(
                dependency,
                source_contract_type="PlanDependency",
                source_record_id=dependency.dependency_id,
                source_file_or_repository=dependency.provenance.get(
                    "source_path", "PlanDependencyRepository"
                ),
                compiled_at=compiled_at,
                related_record_ids=(dependency.dependency_source_id,),
            ),
            payload=payload_for(source_type, **source_payload),
        )
    target_node_id: str | None
    if dependency.action_id != PLAN_SCOPE_ID and dependency.action_id in action_nodes:
        target_node_id = action_nodes[dependency.action_id].node_id
    elif dependency.action_id == PLAN_SCOPE_ID:
        plan_cert = next(
            (
                item
                for item in certificate_nodes.values()
                if item.payload.get("certificate_type") == "PLAN"
            ),
            None,
        )
        target_node_id = plan_cert.node_id if plan_cert else None
    else:
        target_node_id = None
    edge = None
    if target_node_id is not None:
        relation = ACTAHRelationType(dependency.relation_type)
        operator = LogicalOperator(dependency.logical_operator)
        records = (dependency.dependency_id,)
        edge = ACTAHHyperedge(
            hyperedge_id=stable_hyperedge_id(
                (source_node.node_id,),
                (target_node_id,),
                relation,
                operator,
                dependency.logical_group_id,
                records,
            ),
            source_node_ids=(source_node.node_id,),
            target_node_ids=(target_node_id,),
            relation_type=relation,
            logical_operator=operator,
            logical_group_id=dependency.logical_group_id,
            threshold_spec=None,
            is_hard=dependency.is_hard,
            criticality=dependency.criticality,
            confidence=dependency.confidence,
            authority_level=source_node.authority_level.value
            if source_node.authority_level
            else None,
            valid_from=dependency.valid_from,
            valid_until=dependency.valid_until,
            source_version=dependency.source_version,
            snapshot_id=dependency.snapshot_id,
            order_semantics="SOURCE_ORDERED"
            if dependency.relation_type == "DEPENDS_ON"
            and source_type is ACTAHNodeType.ACTION
            else "UNORDERED",
            provenance=provenance_from_record(
                dependency,
                source_contract_type="PlanDependency",
                source_record_id=dependency.dependency_id,
                source_file_or_repository=dependency.provenance.get(
                    "source_path", "PlanDependencyRepository"
                ),
                compiled_at=compiled_at,
            ),
            source_record_ids=records,
            status=AssuranceStatus(dependency.current_status),
        )
    return DependencyProjection(dependency, source_node, target_node_id, edge)


__all__ = ["DependencyProjection", "PLAN_SCOPE_ID", "project_plan_dependency"]
