"""Build ACTAH snapshots from explicit Prompt 2/3 assurance contracts."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from typing import Any, Callable, Iterable, Sequence

from ..contracts import (
    AssuranceCertificate,
    CertificateDependency,
    PlanDependency,
    PlanVersion,
    StateEvent,
    StateSnapshot,
    stable_hash,
    utc_iso,
)
from .adapters import (
    certificate_dependency_edge,
    certificate_identity_edges,
    certificate_node,
    event_node,
    explicit_event_invalidation_edges,
    project_plan_dependency,
)
from .adapters.common import node_from_source, payload_for, provenance_from_record
from .enums import (
    ACTAHNodeType,
    ACTAHRelationType,
    AssuranceStatus,
    GraphCompletenessStatus,
    LogicalOperator,
)
from .errors import ACTAHContractError
from .graph import (
    ACTAHCompletenessReport,
    ACTAHGraph,
    GRAPH_SCHEMA_VERSION,
    GRAPH_VERSION,
)
from .hyperedge import ACTAHHyperedge, stable_hyperedge_id
from .node import ACTAHNode


def _status_from_plan(plan: PlanVersion) -> AssuranceStatus:
    if plan.verification_status == "VERIFIED":
        return AssuranceStatus.VALID
    if plan.verification_status in {"INVALID", "REVOKED"}:
        return AssuranceStatus.INVALID
    return AssuranceStatus.UNKNOWN


def _status_from_value(value: Any) -> AssuranceStatus:
    if value is True or str(value).upper() in {
        "VALID",
        "VERIFIED",
        "APPROVED",
        "CONFIRMED",
        "COMPLETED",
    }:
        return AssuranceStatus.VALID
    if value is False or str(value).upper() in {
        "INVALID",
        "REJECTED",
        "DENIED",
        "FAILED",
        "REVOKED",
    }:
        return AssuranceStatus.INVALID
    if str(value).upper() in {"CONFLICTED", "CONFLICT"}:
        return AssuranceStatus.CONFLICTED
    return AssuranceStatus.UNKNOWN


def _deduplicate(
    records: Iterable[Any], identifier: str, errors: list[str]
) -> list[Any]:
    found: dict[str, Any] = {}
    for record in records:
        key = str(getattr(record, identifier))
        existing = found.get(key)
        if existing is None:
            found[key] = record
        elif existing.to_dict() != record.to_dict():
            errors.append(f"duplicate_record_conflict:{identifier}:{key}")
    return [found[key] for key in sorted(found)]


def _action_and_step_nodes(
    plan: PlanVersion, compiled_at: str
) -> tuple[dict[str, ACTAHNode], dict[str, ACTAHNode], list[ACTAHHyperedge], list[str]]:
    action_nodes: dict[str, ACTAHNode] = {}
    step_nodes: dict[str, ACTAHNode] = {}
    edges: list[ACTAHHyperedge] = []
    errors: list[str] = []
    plan_status = _status_from_plan(plan)
    for step in plan.plan_steps:
        action_id = str(step["action_id"])
        step_id = str(step["step_id"])
        action = action_nodes.get(action_id)
        if action is None:
            action = node_from_source(
                node_type=ACTAHNodeType.ACTION,
                canonical_source_id=action_id,
                scene_id=plan.scene_id,
                incident_id=plan.incident_id,
                plan_id=plan.plan_id,
                plan_version_id=plan.plan_version_id,
                status=plan_status,
                is_hard=True,
                criticality="HIGH",
                confidence=1.0 if plan_status is AssuranceStatus.VALID else 0.0,
                authority_source="escp_verified",
                valid_from=None,
                valid_until=None,
                observed_at=None,
                issued_at=None,
                revoked_at=None,
                source_version=plan.schema_version,
                snapshot_id=plan.based_on_snapshot_id,
                provenance=provenance_from_record(
                    plan,
                    source_contract_type="PlanVersion",
                    source_record_id=plan.plan_version_id,
                    source_file_or_repository="PlanVersionRepository",
                    compiled_at=compiled_at,
                ),
                payload=payload_for(
                    ACTAHNodeType.ACTION,
                    action_id=action_id,
                    catalog_validated_by="Prompt3 PlanVersion compiler",
                    display_label=step.get("display_label"),
                ),
            )
            action_nodes[action_id] = action
        step_node = node_from_source(
            node_type=ACTAHNodeType.PLAN_STEP,
            canonical_source_id=step_id,
            scene_id=plan.scene_id,
            incident_id=plan.incident_id,
            plan_id=plan.plan_id,
            plan_version_id=plan.plan_version_id,
            status=plan_status,
            is_hard=True,
            criticality="HIGH",
            confidence=1.0 if plan_status is AssuranceStatus.VALID else 0.0,
            authority_source="escp_verified",
            valid_from=None,
            valid_until=None,
            observed_at=None,
            issued_at=None,
            revoked_at=None,
            source_version=plan.schema_version,
            snapshot_id=plan.based_on_snapshot_id,
            provenance=provenance_from_record(
                plan,
                source_contract_type="PlanVersion",
                source_record_id=step_id,
                source_file_or_repository="PlanVersionRepository",
                compiled_at=compiled_at,
            ),
            payload=payload_for(
                ACTAHNodeType.PLAN_STEP,
                plan_step_id=step_id,
                action_id=action_id,
                action_node_id=action.node_id,
                ordinal=step["ordinal"],
                status=step.get("status"),
            ),
        )
        step_nodes[step_id] = step_node
        identity = (plan.plan_version_id, step_id, action_id)
        edges.append(
            ACTAHHyperedge(
                hyperedge_id=stable_hyperedge_id(
                    (action.node_id,),
                    (step_node.node_id,),
                    ACTAHRelationType.ENABLES,
                    LogicalOperator.NONE,
                    None,
                    identity,
                ),
                source_node_ids=(action.node_id,),
                target_node_ids=(step_node.node_id,),
                relation_type=ACTAHRelationType.ENABLES,
                logical_operator=LogicalOperator.NONE,
                logical_group_id=None,
                threshold_spec=None,
                is_hard=True,
                criticality="HIGH",
                confidence=1.0,
                authority_level="ESCP_VERIFIED",
                valid_from=None,
                valid_until=None,
                source_version=plan.schema_version,
                snapshot_id=plan.based_on_snapshot_id,
                order_semantics="UNORDERED",
                provenance=provenance_from_record(
                    plan,
                    source_contract_type="PlanVersion",
                    source_record_id=step_id,
                    source_file_or_repository="PlanVersionRepository",
                    compiled_at=compiled_at,
                ),
                source_record_ids=identity,
                status=plan_status,
            )
        )
    for step in plan.plan_steps:
        current = step_nodes[str(step["step_id"])]
        predecessors = {
            str(item)
            for field in ("predecessor_step_ids", "dependency_step_ids")
            for item in step.get(field, [])
        }
        for predecessor_id in sorted(predecessors):
            predecessor = step_nodes.get(predecessor_id)
            if predecessor is None:
                errors.append(f"missing_predecessor_step:{predecessor_id}")
                continue
            records = (plan.plan_version_id, predecessor_id, str(step["step_id"]))
            edges.append(
                ACTAHHyperedge(
                    hyperedge_id=stable_hyperedge_id(
                        (predecessor.node_id,),
                        (current.node_id,),
                        ACTAHRelationType.ENABLES,
                        LogicalOperator.NONE,
                        None,
                        records,
                    ),
                    source_node_ids=(predecessor.node_id,),
                    target_node_ids=(current.node_id,),
                    relation_type=ACTAHRelationType.ENABLES,
                    logical_operator=LogicalOperator.NONE,
                    logical_group_id=None,
                    threshold_spec=None,
                    is_hard=True,
                    criticality="HIGH",
                    confidence=1.0,
                    authority_level="ESCP_VERIFIED",
                    valid_from=None,
                    valid_until=None,
                    source_version=plan.schema_version,
                    snapshot_id=plan.based_on_snapshot_id,
                    order_semantics="SOURCE_ORDERED",
                    provenance=provenance_from_record(
                        plan,
                        source_contract_type="PlanVersion",
                        source_record_id=str(step["step_id"]),
                        source_file_or_repository="PlanVersionRepository",
                        compiled_at=compiled_at,
                    ),
                    source_record_ids=records,
                    status=plan_status,
                )
            )
    return action_nodes, step_nodes, edges, errors


def _merge_logical_edges(edges: list[ACTAHHyperedge]) -> list[ACTAHHyperedge]:
    plain: list[ACTAHHyperedge] = []
    groups: dict[tuple[Any, ...], list[ACTAHHyperedge]] = defaultdict(list)
    for edge in edges:
        if edge.logical_operator is LogicalOperator.NONE:
            plain.append(edge)
        else:
            key = (
                edge.logical_group_id,
                edge.logical_operator,
                edge.relation_type,
                edge.target_node_ids,
                edge.order_semantics,
            )
            groups[key].append(edge)
    for key, members in groups.items():
        if len(members) == 1:
            plain.append(members[0])
            continue
        operator = members[0].logical_operator
        statuses = {item.status for item in members}
        if operator is LogicalOperator.AND:
            status = (
                AssuranceStatus.INVALID
                if AssuranceStatus.INVALID in statuses
                else AssuranceStatus.CONFLICTED
                if AssuranceStatus.CONFLICTED in statuses
                else AssuranceStatus.VALID
                if statuses == {AssuranceStatus.VALID}
                else AssuranceStatus.UNKNOWN
            )
        elif operator is LogicalOperator.OR:
            status = (
                AssuranceStatus.VALID
                if AssuranceStatus.VALID in statuses
                else AssuranceStatus.CONFLICTED
                if AssuranceStatus.CONFLICTED in statuses
                else AssuranceStatus.INVALID
                if statuses == {AssuranceStatus.INVALID}
                else AssuranceStatus.UNKNOWN
            )
        else:
            status = (
                next(iter(statuses)) if len(statuses) == 1 else AssuranceStatus.UNKNOWN
            )
        source_ids = tuple(
            sorted({item for edge in members for item in edge.source_node_ids})
        )
        records = tuple(
            sorted({item for edge in members for item in edge.source_record_ids})
        )
        first = members[0]
        provenance = replace(
            first.provenance,
            related_record_ids=tuple(
                sorted(set((*first.provenance.related_record_ids, *records)))
            ),
        )
        plain.append(
            replace(
                first,
                hyperedge_id=stable_hyperedge_id(
                    source_ids,
                    first.target_node_ids,
                    first.relation_type,
                    first.logical_operator,
                    first.logical_group_id,
                    records,
                ),
                source_node_ids=source_ids,
                source_record_ids=records,
                status=status,
                confidence=min(item.confidence or 0.0 for item in members),
                provenance=provenance,
            )
        )
    unique = {item.hyperedge_id: item for item in plain}
    return [unique[key] for key in sorted(unique)]


def _merge_deferred_or_edges(
    groups: dict[tuple[Any, ...], list[ACTAHHyperedge]],
) -> tuple[list[ACTAHHyperedge], list[str]]:
    """Merge OR members after their individually valid source projections exist."""

    merged: list[ACTAHHyperedge] = []
    violations: list[str] = []
    for key, members in sorted(groups.items(), key=lambda item: str(item[0])):
        group_id, relation_type, target_node_ids, order_semantics = key
        if len(members) < 2:
            violations.append(
                f"logical_group:{group_id}:OR requires at least two members"
            )
            continue
        statuses = {item.status for item in members}
        status = (
            AssuranceStatus.VALID
            if AssuranceStatus.VALID in statuses
            else AssuranceStatus.CONFLICTED
            if AssuranceStatus.CONFLICTED in statuses
            else AssuranceStatus.INVALID
            if statuses == {AssuranceStatus.INVALID}
            else AssuranceStatus.UNKNOWN
        )
        source_ids = tuple(
            sorted({node_id for edge in members for node_id in edge.source_node_ids})
        )
        records = tuple(
            sorted(
                {record_id for edge in members for record_id in edge.source_record_ids}
            )
        )
        first = members[0]
        provenance = replace(
            first.provenance,
            related_record_ids=tuple(
                sorted(set((*first.provenance.related_record_ids, *records)))
            ),
        )
        merged.append(
            replace(
                first,
                hyperedge_id=stable_hyperedge_id(
                    source_ids,
                    target_node_ids,
                    relation_type,
                    LogicalOperator.OR,
                    group_id,
                    records,
                ),
                source_node_ids=source_ids,
                logical_operator=LogicalOperator.OR,
                logical_group_id=group_id,
                source_record_ids=records,
                status=status,
                confidence=min(item.confidence or 0.0 for item in members),
                provenance=provenance,
                order_semantics=order_semantics,
            )
        )
    return merged, violations


def _safety_obligations(
    plan: PlanVersion,
    certificates: Sequence[AssuranceCertificate],
    certificate_nodes: dict[str, ACTAHNode],
    compiled_at: str,
) -> tuple[list[ACTAHNode], list[ACTAHHyperedge]]:
    nodes: list[ACTAHNode] = []
    edges: list[ACTAHHyperedge] = []
    plan_certificate = next(
        (item for item in certificates if item.certificate_type == "PLAN"), None
    )
    if plan_certificate is None:
        return nodes, edges
    certificate_graph_node = certificate_nodes[plan_certificate.certificate_id]
    proof = plan_certificate.proof_payload
    collections = (
        ("MANDATORY_ACTION", proof.get("mandatory_action_results")),
        ("FORBIDDEN_ACTION", proof.get("forbidden_action_results")),
        ("BLOCKED_ACTION", proof.get("blocked_action_results")),
        ("PRECONDITION", proof.get("precondition_results")),
        ("STALE_STATE", proof.get("stale_state_results")),
        ("CONTRADICTION", proof.get("contradiction_results")),
        ("HITL", proof.get("hitl_results")),
    )
    for obligation_type, values in collections:
        if not isinstance(values, dict):
            continue
        for key, value in sorted(values.items()):
            source_id = f"{obligation_type}:{key}"
            status = _status_from_value(value)
            node = node_from_source(
                node_type=ACTAHNodeType.SAFETY_OBLIGATION,
                canonical_source_id=source_id,
                scene_id=plan.scene_id,
                incident_id=plan.incident_id,
                plan_id=plan.plan_id,
                plan_version_id=plan.plan_version_id,
                status=status,
                is_hard=True,
                criticality="HIGH",
                confidence=1.0 if status is AssuranceStatus.VALID else 0.0,
                authority_source="hitl" if obligation_type == "HITL" else "safety",
                valid_from=plan_certificate.valid_from,
                valid_until=plan_certificate.valid_until,
                observed_at=None,
                issued_at=plan_certificate.valid_from,
                revoked_at=None,
                source_version=plan_certificate.verifier_version,
                snapshot_id=plan_certificate.snapshot_id,
                provenance=provenance_from_record(
                    plan_certificate,
                    source_contract_type="AssuranceCertificate.proof_payload",
                    source_record_id=source_id,
                    source_file_or_repository="AssuranceCertificateRepository",
                    compiled_at=compiled_at,
                ),
                payload=payload_for(
                    ACTAHNodeType.SAFETY_OBLIGATION,
                    obligation_id=source_id,
                    obligation_type=obligation_type,
                    scope=str(key),
                    result=value,
                ),
            )
            nodes.append(node)
            relation = (
                ACTAHRelationType.SUPPORTS
                if status is AssuranceStatus.VALID
                else ACTAHRelationType.BLOCKS
            )
            records = (plan_certificate.certificate_id, source_id)
            edges.append(
                ACTAHHyperedge(
                    hyperedge_id=stable_hyperedge_id(
                        (node.node_id,),
                        (certificate_graph_node.node_id,),
                        relation,
                        LogicalOperator.NONE,
                        None,
                        records,
                    ),
                    source_node_ids=(node.node_id,),
                    target_node_ids=(certificate_graph_node.node_id,),
                    relation_type=relation,
                    logical_operator=LogicalOperator.NONE,
                    logical_group_id=None,
                    threshold_spec=None,
                    is_hard=True,
                    criticality="HIGH",
                    confidence=node.confidence,
                    authority_level=node.authority_level.value
                    if node.authority_level
                    else None,
                    valid_from=plan_certificate.valid_from,
                    valid_until=plan_certificate.valid_until,
                    source_version=plan_certificate.verifier_version,
                    snapshot_id=plan_certificate.snapshot_id,
                    order_semantics="UNORDERED",
                    provenance=node.provenance,
                    source_record_ids=records,
                    status=status,
                )
            )
    return nodes, edges


class ACTAHBuilder:
    """Compile existing assurance facts into one immutable ACTAH snapshot."""

    def __init__(self, *, clock: Callable[[], Any]):
        self.clock = clock

    def build(
        self,
        *,
        plan_version: PlanVersion,
        plan_dependencies: Sequence[PlanDependency],
        certificates: Sequence[AssuranceCertificate],
        certificate_dependencies: Sequence[CertificateDependency],
        state_snapshot: StateSnapshot | None,
        state_events: Sequence[StateEvent] = (),
        dependency_compilation_status: str = "UNKNOWN",
        missing_dependency_categories: Sequence[str] = (),
        catalog_action_ids: Sequence[str] | None = None,
    ) -> ACTAHGraph:
        compiled_at = utc_iso(self.clock())
        errors: list[str] = []
        warnings: list[str] = []
        dependencies = _deduplicate(plan_dependencies, "dependency_id", errors)
        certificates = _deduplicate(certificates, "certificate_id", errors)
        certificate_dependencies = _deduplicate(
            certificate_dependencies, "certificate_dependency_id", errors
        )
        events = _deduplicate(state_events, "event_id", errors)
        if state_snapshot and (
            state_snapshot.scene_id != plan_version.scene_id
            or state_snapshot.incident_id != plan_version.incident_id
            or plan_version.based_on_snapshot_id != state_snapshot.snapshot_id
        ):
            errors.append("state_snapshot_scope_mismatch")
        if state_snapshot is None and plan_version.based_on_snapshot_id:
            errors.append("state_snapshot_missing")
        for dependency in dependencies:
            if (
                dependency.plan_version_id != plan_version.plan_version_id
                or dependency.plan_id != plan_version.plan_id
            ):
                errors.append(
                    f"dependency_plan_scope_mismatch:{dependency.dependency_id}"
                )
        for certificate in certificates:
            if certificate.plan_version_id != plan_version.plan_version_id:
                errors.append(
                    f"certificate_plan_scope_mismatch:{certificate.certificate_id}"
                )

        action_nodes, step_nodes, graph_edges, step_errors = _action_and_step_nodes(
            plan_version, compiled_at
        )
        errors.extend(step_errors)
        certificate_nodes = {
            item.certificate_id: certificate_node(
                item, plan_version, compiled_at=compiled_at
            )
            for item in certificates
        }
        nodes: dict[str, ACTAHNode] = {
            item.node_id: item
            for item in (
                *action_nodes.values(),
                *step_nodes.values(),
                *certificate_nodes.values(),
            )
        }
        dependency_nodes: dict[str, ACTAHNode] = {}
        source_nodes: dict[str, ACTAHNode] = {}
        dependency_edges: list[ACTAHHyperedge] = []
        deferred_or_edges: dict[tuple[Any, ...], list[ACTAHHyperedge]] = defaultdict(
            list
        )
        logical_violations: list[str] = []
        for dependency in dependencies:
            projection_dependency = dependency
            if dependency.logical_operator == LogicalOperator.OR.value:
                projection_dependency = replace(
                    dependency,
                    logical_operator=LogicalOperator.NONE.value,
                    logical_group_id=None,
                )
            try:
                projection = project_plan_dependency(
                    projection_dependency,
                    plan_version,
                    snapshot=state_snapshot,
                    action_nodes=action_nodes,
                    certificate_nodes=certificate_nodes,
                    compiled_at=compiled_at,
                )
            except ACTAHContractError as exc:
                logical_violations.append(
                    f"dependency_projection:{dependency.dependency_id}:{exc}"
                )
                continue
            existing = nodes.get(projection.source_node.node_id)
            if (
                existing is not None
                and existing.to_dict() != projection.source_node.to_dict()
            ):
                errors.append(
                    f"source_node_identity_conflict:{dependency.dependency_id}"
                )
            else:
                nodes[projection.source_node.node_id] = projection.source_node
            dependency_nodes[dependency.dependency_id] = projection.source_node
            source_nodes[dependency.dependency_source_id] = projection.source_node
            if projection.edge is None:
                errors.append(f"dependency_target_missing:{dependency.dependency_id}")
            elif dependency.logical_operator == LogicalOperator.OR.value:
                deferred_or_edges[
                    (
                        dependency.logical_group_id,
                        projection.edge.relation_type,
                        projection.edge.target_node_ids,
                        projection.edge.order_semantics,
                    )
                ].append(projection.edge)
            else:
                dependency_edges.append(projection.edge)
        graph_edges.extend(_merge_logical_edges(dependency_edges))
        merged_or_edges, deferred_violations = _merge_deferred_or_edges(
            deferred_or_edges
        )
        graph_edges.extend(merged_or_edges)
        logical_violations.extend(deferred_violations)

        for certificate in certificates:
            graph_edges.extend(
                certificate_identity_edges(
                    certificate,
                    certificate_nodes[certificate.certificate_id],
                    action_nodes=action_nodes,
                    plan_step_nodes=step_nodes,
                    compiled_at=compiled_at,
                )
            )
        for link in certificate_dependencies:
            certificate_graph_node = certificate_nodes.get(link.certificate_id)
            dependency_graph_node = dependency_nodes.get(link.dependency_id)
            if certificate_graph_node is None or dependency_graph_node is None:
                errors.append(
                    f"certificate_dependency_reference_missing:{link.certificate_dependency_id}"
                )
                continue
            graph_edges.append(
                certificate_dependency_edge(
                    link,
                    certificate_graph_node,
                    dependency_graph_node,
                    compiled_at=compiled_at,
                )
            )
        link_certificates = {item.certificate_id for item in certificate_dependencies}
        for certificate in certificates:
            if certificate.certificate_id not in link_certificates:
                errors.append(
                    f"certificate_dependencies_missing:{certificate.certificate_id}"
                )

        obligation_nodes, obligation_edges = _safety_obligations(
            plan_version, certificates, certificate_nodes, compiled_at
        )
        nodes.update({item.node_id: item for item in obligation_nodes})
        graph_edges.extend(obligation_edges)

        for event in events:
            event_graph_node = event_node(event, plan_version, compiled_at=compiled_at)
            nodes[event_graph_node.node_id] = event_graph_node
            graph_edges.extend(
                explicit_event_invalidation_edges(
                    event, event_graph_node, source_nodes, compiled_at=compiled_at
                )
            )

        unresolved_hard = [
            item.dependency_id
            for item in dependencies
            if item.is_hard and item.current_status != "VALID"
        ] + [
            item.certificate_id
            for item in certificates
            if item.verification_status != "VERIFIED"
        ]
        if dependency_compilation_status == "INVALID" or any(
            item.startswith(
                (
                    "duplicate_record_conflict",
                    "dependency_plan_scope_mismatch",
                    "certificate_plan_scope_mismatch",
                )
            )
            for item in errors
        ):
            completeness_status = GraphCompletenessStatus.INVALID
        elif (
            errors
            or unresolved_hard
            or dependency_compilation_status in {"INCOMPLETE", "UNKNOWN"}
        ):
            completeness_status = GraphCompletenessStatus.INCOMPLETE
        elif dependency_compilation_status == "PARTIAL" or warnings:
            completeness_status = GraphCompletenessStatus.PARTIAL
        else:
            completeness_status = GraphCompletenessStatus.COMPLETE
        catalog = tuple(sorted(set(catalog_action_ids or action_nodes)))
        if catalog_action_ids is None:
            warnings.append("catalog_scope_inherited_from_prompt3_validated_plan")
        missing_node_types = []
        expected_by_category = {
            "RULE": ACTAHNodeType.RULE,
            "EVIDENCE": ACTAHNodeType.EVIDENCE,
            "STATE": ACTAHNodeType.DYNAMIC_STATE,
            "PRECONDITION": ACTAHNodeType.PRECONDITION,
            "CONFIRMATION": ACTAHNodeType.HUMAN_CONFIRMATION,
            "RESOURCE": ACTAHNodeType.RESOURCE_VERSION,
            "AUTHORITY": ACTAHNodeType.RESOURCE_VERSION,
            "RELEASE_OBLIGATION": ACTAHNodeType.RELEASE_OBLIGATION,
        }
        present_types = {item.node_type for item in nodes.values()}
        for category in sorted({item.dependency_type for item in dependencies}):
            node_type = expected_by_category[category]
            if node_type not in present_types and not (
                category == "PRECONDITION" and ACTAHNodeType.ACTION in present_types
            ):
                missing_node_types.append(node_type.value)

        source_bundle_hash = stable_hash(
            {
                "plan_hash": plan_version.plan_hash,
                "dependency_hashes": sorted(
                    item.dependency_hash() for item in dependencies
                ),
                "certificate_hashes": sorted(
                    item.certificate_hash for item in certificates
                ),
                "certificate_dependencies": sorted(
                    item.stable_hash() for item in certificate_dependencies
                ),
                "snapshot_hash": state_snapshot.snapshot_hash
                if state_snapshot
                else None,
                "event_hashes": sorted(item.stable_hash() for item in events),
                "dependency_compilation_status": dependency_compilation_status,
            }
        )
        graph_id = f"ACTAH_GRAPH_{stable_hash({'plan_version_id': plan_version.plan_version_id, 'snapshot_id': plan_version.based_on_snapshot_id, 'source_bundle_hash': source_bundle_hash})[:24].upper()}"
        completeness = ACTAHCompletenessReport(
            missing_node_types=tuple(sorted(set(missing_node_types))),
            missing_dependency_categories=tuple(
                sorted(set(missing_dependency_categories))
            ),
            unresolved_references=tuple(sorted(set(errors))),
            temporal_violations=(),
            authority_violations=(),
            logical_violations=tuple(sorted(set(logical_violations))),
            warnings=tuple(sorted(set(warnings))),
            dependency_compilation_status=dependency_compilation_status,
        )
        plan_lineage = (
            ((plan_version.parent_plan_version_id, plan_version.plan_version_id),)
            if plan_version.parent_plan_version_id
            else ()
        )
        certificate_lineage = tuple(
            sorted(
                (str(parent), item.certificate_id)
                for item in certificates
                if (parent := item.provenance.get("parent_certificate_id"))
            )
        )
        graph = ACTAHGraph(
            graph_id=graph_id,
            scene_id=plan_version.scene_id,
            incident_id=plan_version.incident_id,
            plan_id=plan_version.plan_id,
            plan_version_id=plan_version.plan_version_id,
            snapshot_id=plan_version.based_on_snapshot_id,
            catalog_action_ids=catalog,
            nodes=tuple(sorted(nodes.values(), key=lambda item: item.node_id)),
            hyperedges=tuple(
                sorted(
                    {item.hyperedge_id: item for item in graph_edges}.values(),
                    key=lambda item: item.hyperedge_id,
                )
            ),
            plan_version_lineage=plan_lineage,
            certificate_lineage=certificate_lineage,
            graph_completeness_status=completeness_status,
            completeness=completeness,
            schema_version=GRAPH_SCHEMA_VERSION,
            graph_version=GRAPH_VERSION,
            created_at=compiled_at,
            source_bundle_hash=source_bundle_hash,
            real_world_execution_allowed=False,
        )
        report = graph.validate(at_time=compiled_at)
        if (
            report.errors
            and graph.graph_completeness_status is not GraphCompletenessStatus.INVALID
        ):
            graph = replace(
                graph,
                graph_completeness_status=GraphCompletenessStatus.INVALID,
                completeness=replace(
                    graph.completeness,
                    logical_violations=tuple(
                        sorted(
                            set(
                                (
                                    *graph.completeness.logical_violations,
                                    *report.error_codes,
                                )
                            )
                        )
                    ),
                ),
            )
        return graph


__all__ = ["ACTAHBuilder"]
