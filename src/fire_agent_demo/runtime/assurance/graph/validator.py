"""Deterministic, non-mutating semantic validator for ACTAH."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Iterable

from ..contracts.common import canonical_json, parse_utc_iso
from .enums import (
    ACTAHNodeType,
    ACTAHRelationType,
    AssuranceStatus,
    AuthorityLevel,
    GraphCompletenessStatus,
    LogicalOperator,
)
from .graph import ACTAHGraph
from .hyperedge import stable_hyperedge_id
from .node import stable_node_id
from .semantics import (
    RELATION_COMPATIBILITY,
    is_expired,
    is_version_compatible,
    relation_is_compatible,
)


@dataclass(frozen=True, slots=True)
class ValidationIssue:
    code: str
    message: str
    severity: str
    object_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "severity": self.severity,
            "object_id": self.object_id,
        }


@dataclass(frozen=True, slots=True)
class ACTAHValidationReport:
    is_valid: bool
    issues: tuple[ValidationIssue, ...]
    checked_at: str
    schema_version: str = "a-cham-actah-validation-report-v1"

    @property
    def errors(self) -> tuple[ValidationIssue, ...]:
        return tuple(item for item in self.issues if item.severity == "ERROR")

    @property
    def warnings(self) -> tuple[ValidationIssue, ...]:
        return tuple(item for item in self.issues if item.severity == "WARNING")

    @property
    def error_codes(self) -> tuple[str, ...]:
        return tuple(sorted({item.code for item in self.errors}))

    def to_dict(self) -> dict[str, Any]:
        return {
            "is_valid": self.is_valid,
            "issues": [item.to_dict() for item in self.issues],
            "checked_at": self.checked_at,
            "schema_version": self.schema_version,
        }


def _cycle_nodes(pairs: Iterable[tuple[str, str]]) -> tuple[str, ...]:
    adjacency: dict[str, set[str]] = {}
    nodes: set[str] = set()
    for source, target in pairs:
        adjacency.setdefault(source, set()).add(target)
        nodes.update((source, target))
    indegree = {node: 0 for node in nodes}
    for targets in adjacency.values():
        for target in targets:
            indegree[target] += 1
    queue = sorted(node for node, degree in indegree.items() if degree == 0)
    visited = 0
    while queue:
        node = queue.pop(0)
        visited += 1
        for target in sorted(adjacency.get(node, set())):
            indegree[target] -= 1
            if indegree[target] == 0:
                queue.append(target)
                queue.sort()
    return (
        tuple(sorted(node for node, degree in indegree.items() if degree > 0))
        if visited != len(nodes)
        else ()
    )


def _issue(
    code: str, message: str, object_id: str | None = None, *, warning: bool = False
) -> ValidationIssue:
    return ValidationIssue(code, message, "WARNING" if warning else "ERROR", object_id)


def validate_actah_graph(
    graph: ACTAHGraph,
    *,
    at_time: datetime | str | None = None,
) -> ACTAHValidationReport:
    """Report graph invariants without changing any graph field."""
    when = graph.created_at if at_time is None else at_time
    parsed_when = parse_utc_iso(when) if isinstance(when, str) else when
    if parsed_when.tzinfo is None:
        raise ValueError("validator at_time must be timezone-aware")
    checked_at = parsed_when.astimezone(timezone.utc).isoformat()
    issues: list[ValidationIssue] = []
    nodes = graph.node_map
    source_identities: dict[tuple[Any, ...], str] = {}

    for node in graph.nodes:
        expected_node_id = stable_node_id(
            node.node_type,
            node.canonical_source_id or node.node_id,
            node.plan_version_id,
            node.snapshot_id,
            node.source_version,
        )
        if node.canonical_source_id and node.node_id != expected_node_id:
            issues.append(
                _issue(
                    "IDENTITY_NODE_ID_MISMATCH",
                    "node ID does not match canonical identity fields",
                    node.node_id,
                )
            )
        identity = (
            node.node_type.value,
            node.canonical_source_id,
            node.plan_version_id,
            node.snapshot_id,
            node.source_version,
        )
        previous_identity = source_identities.setdefault(identity, node.node_id)
        if previous_identity != node.node_id:
            issues.append(
                _issue(
                    "IDENTITY_SOURCE_MAPPING_CONFLICT",
                    "canonical source maps to multiple nodes in one version",
                    node.node_id,
                )
            )
        if node.scene_id != graph.scene_id or node.incident_id != graph.incident_id:
            issues.append(
                _issue(
                    "SCOPE_SCENE_INCIDENT_MISMATCH",
                    "node scene/incident scope differs from graph",
                    node.node_id,
                )
            )
        if node.plan_id not in {None, graph.plan_id} or node.plan_version_id not in {
            None,
            graph.plan_version_id,
        }:
            issues.append(
                _issue(
                    "SCOPE_PLAN_VERSION_MISMATCH",
                    "node plan scope differs from graph",
                    node.node_id,
                )
            )
        if (
            node.node_type is ACTAHNodeType.DYNAMIC_STATE
            and graph.snapshot_id
            and node.snapshot_id != graph.snapshot_id
        ):
            issues.append(
                _issue(
                    "TEMPORAL_SNAPSHOT_MISMATCH",
                    "dynamic state is not bound to graph snapshot",
                    node.node_id,
                )
            )
        if node.status is AssuranceStatus.VALID and is_expired(node, checked_at):
            issues.append(
                _issue(
                    "TEMPORAL_VALID_EXPIRED",
                    "expired node is marked VALID",
                    node.node_id,
                )
            )
        if node.node_type is ACTAHNodeType.ASSURANCE_CERTIFICATE:
            issued_by = str(node.payload.get("issued_by") or "").lower()
            if (
                node.authority_level is AuthorityLevel.AGENT_BRAIN_CANDIDATE
                or "agent_brain" in issued_by
                or issued_by == "agent brain"
            ):
                issues.append(
                    _issue(
                        "AUTH_AGENT_BRAIN_CERTIFICATE",
                        "Agent Brain cannot issue a certificate",
                        node.node_id,
                    )
                )
            if node.status is AssuranceStatus.VALID and str(
                node.payload.get("safety_decision_status") or ""
            ).lower() in {
                "blocked",
                "denied",
                "unavailable_fail_closed",
                "revision_required",
            }:
                issues.append(
                    _issue(
                        "AUTH_SAFETY_DENY_OVERRIDDEN",
                        "VALID certificate conflicts with deterministic Safety deny",
                        node.node_id,
                    )
                )
            if node.payload.get("plan_version_id") != graph.plan_version_id:
                issues.append(
                    _issue(
                        "LINEAGE_CERTIFICATE_PLAN_MISMATCH",
                        "certificate plan version differs from graph",
                        node.node_id,
                    )
                )
            if (
                node.payload.get("verification_status") == "REVOKED"
                and node.status is AssuranceStatus.VALID
            ):
                issues.append(
                    _issue(
                        "TEMPORAL_REVOKED_CERTIFICATE_VALID",
                        "revoked certificate cannot be VALID",
                        node.node_id,
                    )
                )
            if node.payload.get("release_eligibility") == "ELIGIBLE":
                final_reference = node.payload.get("final_gate_reference") or {}
                if final_reference.get("release_status") not in {
                    "released",
                    "released_with_disclosures",
                }:
                    issues.append(
                        _issue(
                            "AUTH_RELEASE_WITHOUT_FINAL_GATE",
                            "eligible certificate lacks released Final Gate reference",
                            node.node_id,
                        )
                    )
        if (
            node.node_type is ACTAHNodeType.HUMAN_CONFIRMATION
            and node.authority_level is not AuthorityLevel.HITL_AUTHORITY
        ):
            issues.append(
                _issue(
                    "AUTH_HITL_SOURCE_INVALID",
                    "confirmation must originate from HITL authority",
                    node.node_id,
                )
            )
        if (
            node.node_type is ACTAHNodeType.RELEASE_OBLIGATION
            and node.authority_level is not AuthorityLevel.FINAL_GATE_AUTHORITY
        ):
            issues.append(
                _issue(
                    "AUTH_RELEASE_SOURCE_INVALID",
                    "release obligation must retain Final Gate authority",
                    node.node_id,
                )
            )

    group_scope: dict[str, tuple[tuple[str, ...], str, str]] = {}
    semantic_edges: dict[tuple[Any, ...], set[AssuranceStatus]] = {}
    for edge in graph.hyperedges:
        expected_edge_id = stable_hyperedge_id(
            edge.source_node_ids,
            edge.target_node_ids,
            edge.relation_type,
            edge.logical_operator,
            edge.logical_group_id,
            edge.source_record_ids,
        )
        if edge.hyperedge_id != expected_edge_id:
            issues.append(
                _issue(
                    "IDENTITY_EDGE_ID_MISMATCH",
                    "hyperedge ID does not match canonical identity fields",
                    edge.hyperedge_id,
                )
            )
        identifiers = set(edge.source_node_ids) | set(edge.target_node_ids)
        missing = identifiers - set(nodes)
        if missing:
            issues.append(
                _issue(
                    "IDENTITY_EDGE_ENDPOINT_MISSING",
                    f"missing endpoints: {sorted(missing)}",
                    edge.hyperedge_id,
                )
            )
            continue
        if edge.status is AssuranceStatus.VALID and is_expired(edge, checked_at):
            issues.append(
                _issue(
                    "TEMPORAL_VALID_EXPIRED",
                    "expired edge is marked VALID",
                    edge.hyperedge_id,
                )
            )
        compatibility = RELATION_COMPATIBILITY[edge.relation_type]
        for source_id in edge.source_node_ids:
            for target_id in edge.target_node_ids:
                source = nodes[source_id]
                target = nodes[target_id]
                if not relation_is_compatible(
                    edge.relation_type, source.node_type, target.node_type
                ):
                    issues.append(
                        _issue(
                            "TYPE_RELATION_INCOMPATIBLE",
                            f"{source.node_type.value}->{edge.relation_type.value}->{target.node_type.value}",
                            edge.hyperedge_id,
                        )
                    )
                if not is_version_compatible(
                    source.plan_version_id,
                    target.plan_version_id,
                    allow_cross_plan_version=compatibility.allow_cross_plan_version,
                ):
                    issues.append(
                        _issue(
                            "LINEAGE_CROSS_VERSION_EDGE",
                            "edge crosses plan version without permission",
                            edge.hyperedge_id,
                        )
                    )
        if edge.logical_group_id:
            scope = (
                tuple(sorted(edge.target_node_ids)),
                edge.logical_operator.value,
                edge.relation_type.value,
            )
            previous = group_scope.setdefault(edge.logical_group_id, scope)
            if previous != scope:
                issues.append(
                    _issue(
                        "LOGICAL_GROUP_SCOPE_MISMATCH",
                        "logical group crosses target/operator scope",
                        edge.hyperedge_id,
                    )
                )
        if (
            edge.logical_operator in {LogicalOperator.AND, LogicalOperator.OR}
            and len(edge.source_node_ids) < 2
        ):
            issues.append(
                _issue(
                    "LOGICAL_GROUP_TOO_SMALL",
                    "AND/OR group requires at least two sources",
                    edge.hyperedge_id,
                )
            )
        semantic_key = (
            tuple(sorted(edge.source_node_ids)),
            tuple(sorted(edge.target_node_ids)),
            edge.relation_type.value,
            edge.logical_operator.value,
            edge.logical_group_id,
        )
        semantic_edges.setdefault(semantic_key, set()).add(edge.status)

    for key, statuses in semantic_edges.items():
        if len(statuses) > 1 and AssuranceStatus.CONFLICTED not in statuses:
            issues.append(
                _issue(
                    "LOGICAL_CONFLICT_UNMARKED",
                    f"duplicate semantic edge has conflicting statuses: {key}",
                )
            )

    action_nodes = {
        str(node.canonical_source_id): node
        for node in graph.nodes
        if node.node_type is ACTAHNodeType.ACTION and node.canonical_source_id
    }
    if graph.catalog_action_ids:
        for action_id in action_nodes:
            if action_id not in graph.catalog_action_ids:
                issues.append(
                    _issue(
                        "AUTH_CATALOG_EXTERNAL_ACTION",
                        "action is outside catalog",
                        action_nodes[action_id].node_id,
                    )
                )
    for step in graph.nodes_by_type(ACTAHNodeType.PLAN_STEP):
        action_id = str(step.payload.get("action_id") or "")
        action_node_id = step.payload.get("action_node_id")
        if action_id not in action_nodes or action_node_id not in nodes:
            issues.append(
                _issue(
                    "IDENTITY_ORPHAN_PLAN_STEP",
                    "PlanStep has no corresponding Action",
                    step.node_id,
                )
            )

    plan_step_pairs: list[tuple[str, str]] = []
    action_pairs: list[tuple[str, str]] = []
    for edge in graph.hyperedges:
        if edge.relation_type not in {
            ACTAHRelationType.ENABLES,
            ACTAHRelationType.DEPENDS_ON,
        }:
            continue
        for source_id in edge.source_node_ids:
            for target_id in edge.target_node_ids:
                if source_id not in nodes or target_id not in nodes:
                    continue
                pair = (source_id, target_id)
                if (
                    nodes[source_id].node_type is ACTAHNodeType.PLAN_STEP
                    and nodes[target_id].node_type is ACTAHNodeType.PLAN_STEP
                ):
                    plan_step_pairs.append(pair)
                if (
                    nodes[source_id].node_type is ACTAHNodeType.ACTION
                    and nodes[target_id].node_type is ACTAHNodeType.ACTION
                ):
                    action_pairs.append(pair)
    for pairs, code in (
        (plan_step_pairs, "CYCLE_PLAN_STEP_PREDECESSOR"),
        (action_pairs, "CYCLE_ACTION_DEPENDENCY"),
        (graph.plan_version_lineage, "CYCLE_PLAN_VERSION_LINEAGE"),
        (graph.certificate_lineage, "CYCLE_CERTIFICATE_LINEAGE"),
    ):
        cycle = _cycle_nodes(pairs)
        if cycle:
            issues.append(_issue(code, f"cycle detected: {list(cycle)}"))

    hard_unresolved = [
        item.node_id
        for item in graph.nodes
        if item.is_hard
        and item.status
        in {
            AssuranceStatus.UNKNOWN,
            AssuranceStatus.CONFLICTED,
            AssuranceStatus.INVALID,
        }
    ] + [
        item.hyperedge_id
        for item in graph.hyperedges
        if item.is_hard
        and item.status
        in {
            AssuranceStatus.UNKNOWN,
            AssuranceStatus.CONFLICTED,
            AssuranceStatus.INVALID,
        }
    ]
    if (
        hard_unresolved
        and graph.graph_completeness_status is GraphCompletenessStatus.COMPLETE
    ):
        issues.append(
            _issue(
                "COMPLETENESS_HARD_UNRESOLVED",
                "COMPLETE graph contains unresolved hard assurance objects",
            )
        )
    if (
        graph.completeness.dependency_compilation_status
        in {"INCOMPLETE", "INVALID", "UNKNOWN"}
        and graph.graph_completeness_status is GraphCompletenessStatus.COMPLETE
    ):
        issues.append(
            _issue(
                "COMPLETENESS_DEPENDENCY_STATUS",
                "dependency compilation status forbids COMPLETE graph",
            )
        )
    if graph.graph_completeness_status is GraphCompletenessStatus.INVALID:
        issues.append(
            _issue(
                "COMPLETENESS_GRAPH_DECLARED_INVALID",
                "graph builder declared the graph invalid",
            )
        )

    canonical_json(graph.to_dict())
    ordered = tuple(
        sorted(
            issues,
            key=lambda item: (
                item.severity,
                item.code,
                item.object_id or "",
                item.message,
            ),
        )
    )
    return ACTAHValidationReport(
        is_valid=not any(item.severity == "ERROR" for item in ordered),
        issues=ordered,
        checked_at=checked_at,
    )


__all__ = [
    "ACTAHValidationReport",
    "ValidationIssue",
    "validate_actah_graph",
]
