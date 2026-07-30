"""Immutable ACTAH graph snapshot Contract and structural operations."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Iterable, Mapping

from ..contracts.common import canonical_json, parse_utc_iso, require_text
from .enums import (
    ACTAHNodeType,
    ACTAHRelationType,
    GraphCompletenessStatus,
)
from .errors import ACTAHContractError
from .hyperedge import ACTAHHyperedge
from .node import ACTAHNode


GRAPH_SCHEMA_VERSION = "a-cham-actah-graph-v1"
GRAPH_VERSION = "ACTAH-v1"
COMPLETENESS_SCHEMA_VERSION = "a-cham-actah-completeness-v1"


def _unique_text_tuple(values: Iterable[str], field: str) -> tuple[str, ...]:
    result = tuple(str(item) for item in values)
    if len(result) != len(set(result)):
        raise ACTAHContractError(f"{field} values must be unique")
    for item in result:
        require_text(item, field)
    return result


@dataclass(frozen=True, slots=True)
class ACTAHCompletenessReport:
    missing_node_types: tuple[str, ...]
    missing_dependency_categories: tuple[str, ...]
    unresolved_references: tuple[str, ...]
    temporal_violations: tuple[str, ...]
    authority_violations: tuple[str, ...]
    logical_violations: tuple[str, ...]
    warnings: tuple[str, ...]
    dependency_compilation_status: str
    schema_version: str = COMPLETENESS_SCHEMA_VERSION

    def __post_init__(self) -> None:
        for name in (
            "missing_node_types",
            "missing_dependency_categories",
            "unresolved_references",
            "temporal_violations",
            "authority_violations",
            "logical_violations",
            "warnings",
        ):
            _unique_text_tuple(getattr(self, name), name)
        if self.dependency_compilation_status not in {
            "COMPLETE",
            "PARTIAL",
            "INCOMPLETE",
            "INVALID",
            "UNKNOWN",
        }:
            raise ACTAHContractError("invalid dependency compilation status")
        if self.schema_version != COMPLETENESS_SCHEMA_VERSION:
            raise ACTAHContractError("unsupported completeness schema")

    def to_dict(self) -> dict[str, Any]:
        return {
            "missing_node_types": list(self.missing_node_types),
            "missing_dependency_categories": list(self.missing_dependency_categories),
            "unresolved_references": list(self.unresolved_references),
            "temporal_violations": list(self.temporal_violations),
            "authority_violations": list(self.authority_violations),
            "logical_violations": list(self.logical_violations),
            "warnings": list(self.warnings),
            "dependency_compilation_status": self.dependency_compilation_status,
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ACTAHCompletenessReport":
        expected = set(cls.__dataclass_fields__)
        unknown = set(payload) - expected
        if unknown:
            raise ACTAHContractError(f"unknown completeness fields: {sorted(unknown)}")
        return cls(
            missing_node_types=tuple(payload["missing_node_types"]),
            missing_dependency_categories=tuple(
                payload["missing_dependency_categories"]
            ),
            unresolved_references=tuple(payload["unresolved_references"]),
            temporal_violations=tuple(payload["temporal_violations"]),
            authority_violations=tuple(payload["authority_violations"]),
            logical_violations=tuple(payload["logical_violations"]),
            warnings=tuple(payload["warnings"]),
            dependency_compilation_status=str(payload["dependency_compilation_status"]),
            schema_version=str(payload["schema_version"]),
        )

    def semantic_dict(self) -> dict[str, Any]:
        payload = self.to_dict()
        payload["warnings"] = sorted(payload["warnings"])
        return payload


@dataclass(frozen=True, slots=True)
class ACTAHGraph:
    graph_id: str
    scene_id: str
    incident_id: str
    plan_id: str
    plan_version_id: str
    snapshot_id: str | None
    catalog_action_ids: tuple[str, ...]
    nodes: tuple[ACTAHNode, ...]
    hyperedges: tuple[ACTAHHyperedge, ...]
    plan_version_lineage: tuple[tuple[str, str], ...]
    certificate_lineage: tuple[tuple[str, str], ...]
    graph_completeness_status: GraphCompletenessStatus
    completeness: ACTAHCompletenessReport
    schema_version: str
    graph_version: str
    created_at: str
    source_bundle_hash: str
    real_world_execution_allowed: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.graph_completeness_status, GraphCompletenessStatus):
            object.__setattr__(
                self,
                "graph_completeness_status",
                GraphCompletenessStatus(self.graph_completeness_status),
            )
        for name in (
            "graph_id",
            "scene_id",
            "incident_id",
            "plan_id",
            "plan_version_id",
            "source_bundle_hash",
        ):
            require_text(getattr(self, name), name)
        if self.snapshot_id is not None:
            require_text(self.snapshot_id, "snapshot_id")
        parse_utc_iso(self.created_at)
        if (
            self.schema_version != GRAPH_SCHEMA_VERSION
            or self.graph_version != GRAPH_VERSION
        ):
            raise ACTAHContractError("unsupported ACTAH graph schema/version")
        if self.real_world_execution_allowed is not False:
            raise ACTAHContractError("ACTAH cannot authorize real-world execution")
        if not isinstance(self.completeness, ACTAHCompletenessReport):
            raise ACTAHContractError("graph completeness must be typed")
        _unique_text_tuple(self.catalog_action_ids, "catalog_action_ids")
        node_ids = [item.node_id for item in self.nodes]
        edge_ids = [item.hyperedge_id for item in self.hyperedges]
        if len(node_ids) != len(set(node_ids)):
            raise ACTAHContractError("ACTAH graph has duplicate node IDs")
        if len(edge_ids) != len(set(edge_ids)):
            raise ACTAHContractError("ACTAH graph has duplicate edge IDs")
        for relation_set, name in (
            (self.plan_version_lineage, "plan_version_lineage"),
            (self.certificate_lineage, "certificate_lineage"),
        ):
            for pair in relation_set:
                if len(pair) != 2 or pair[0] == pair[1]:
                    raise ACTAHContractError(f"invalid {name} pair")
                require_text(pair[0], name)
                require_text(pair[1], name)

    @property
    def node_map(self) -> dict[str, ACTAHNode]:
        return {item.node_id: item for item in self.nodes}

    @property
    def hyperedge_map(self) -> dict[str, ACTAHHyperedge]:
        return {item.hyperedge_id: item for item in self.hyperedges}

    def add_node(self, node: ACTAHNode) -> "ACTAHGraph":
        if node.node_id in self.node_map:
            raise ACTAHContractError(f"duplicate node: {node.node_id}")
        return replace(
            self,
            nodes=tuple(sorted((*self.nodes, node), key=lambda item: item.node_id)),
        )

    def add_hyperedge(self, edge: ACTAHHyperedge) -> "ACTAHGraph":
        if edge.hyperedge_id in self.hyperedge_map:
            raise ACTAHContractError(f"duplicate hyperedge: {edge.hyperedge_id}")
        missing = (set(edge.source_node_ids) | set(edge.target_node_ids)) - set(
            self.node_map
        )
        if missing:
            raise ACTAHContractError(f"hyperedge endpoint missing: {sorted(missing)}")
        return replace(
            self,
            hyperedges=tuple(
                sorted((*self.hyperedges, edge), key=lambda item: item.hyperedge_id)
            ),
        )

    def get_node(self, node_id: str) -> ACTAHNode | None:
        return self.node_map.get(node_id)

    def get_hyperedge(self, hyperedge_id: str) -> ACTAHHyperedge | None:
        return self.hyperedge_map.get(hyperedge_id)

    def nodes_by_type(self, node_type: ACTAHNodeType | str) -> tuple[ACTAHNode, ...]:
        target = ACTAHNodeType(node_type)
        return tuple(item for item in self.nodes if item.node_type is target)

    def edges_by_relation(
        self, relation: ACTAHRelationType | str
    ) -> tuple[ACTAHHyperedge, ...]:
        target = ACTAHRelationType(relation)
        return tuple(item for item in self.hyperedges if item.relation_type is target)

    def incoming(self, node_id: str) -> tuple[ACTAHHyperedge, ...]:
        return tuple(
            item for item in self.hyperedges if node_id in item.target_node_ids
        )

    def outgoing(self, node_id: str) -> tuple[ACTAHHyperedge, ...]:
        return tuple(
            item for item in self.hyperedges if node_id in item.source_node_ids
        )

    def dependencies_of(self, node_id: str) -> tuple[ACTAHNode, ...]:
        identifiers: set[str] = set()
        for edge in self.incoming(node_id):
            identifiers.update(edge.source_node_ids)
        for edge in self.outgoing(node_id):
            if edge.relation_type is ACTAHRelationType.DEPENDS_ON:
                identifiers.update(edge.target_node_ids)
        return tuple(
            self.node_map[item] for item in sorted(identifiers) if item in self.node_map
        )

    def dependents_of(self, node_id: str) -> tuple[ACTAHNode, ...]:
        identifiers: set[str] = set()
        for edge in self.outgoing(node_id):
            if edge.relation_type is not ACTAHRelationType.DEPENDS_ON:
                identifiers.update(edge.target_node_ids)
        for edge in self.incoming(node_id):
            if edge.relation_type is ACTAHRelationType.DEPENDS_ON:
                identifiers.update(edge.source_node_ids)
        return tuple(
            self.node_map[item] for item in sorted(identifiers) if item in self.node_map
        )

    def subgraph(self, node_ids: Iterable[str]) -> "ACTAHGraph":
        selected = set(node_ids)
        nodes = tuple(item for item in self.nodes if item.node_id in selected)
        edges = tuple(
            item
            for item in self.hyperedges
            if set(item.source_node_ids) | set(item.target_node_ids) <= selected
        )
        if len(nodes) == len(self.nodes):
            return replace(self, nodes=nodes, hyperedges=edges)
        return replace(
            self,
            nodes=nodes,
            hyperedges=edges,
            graph_completeness_status=GraphCompletenessStatus.PARTIAL,
            completeness=replace(
                self.completeness,
                warnings=tuple(
                    sorted(
                        set(
                            (
                                *self.completeness.warnings,
                                "structural_query_subgraph_not_full_snapshot",
                            )
                        )
                    )
                ),
            ),
        )

    def validate(self, *, at_time: str | None = None):
        from .validator import validate_actah_graph

        return validate_actah_graph(self, at_time=at_time)

    def fingerprint(self) -> str:
        from .fingerprint import compute_actah_fingerprint

        return compute_actah_fingerprint(self)

    def to_dict(self) -> dict[str, Any]:
        return {
            "graph_id": self.graph_id,
            "scene_id": self.scene_id,
            "incident_id": self.incident_id,
            "plan_id": self.plan_id,
            "plan_version_id": self.plan_version_id,
            "snapshot_id": self.snapshot_id,
            "catalog_action_ids": list(self.catalog_action_ids),
            "nodes": [
                item.to_dict()
                for item in sorted(self.nodes, key=lambda item: item.node_id)
            ],
            "hyperedges": [
                item.to_dict()
                for item in sorted(self.hyperedges, key=lambda item: item.hyperedge_id)
            ],
            "plan_version_lineage": [list(item) for item in self.plan_version_lineage],
            "certificate_lineage": [list(item) for item in self.certificate_lineage],
            "graph_completeness_status": self.graph_completeness_status.value,
            "completeness": self.completeness.to_dict(),
            "schema_version": self.schema_version,
            "graph_version": self.graph_version,
            "created_at": self.created_at,
            "source_bundle_hash": self.source_bundle_hash,
            "real_world_execution_allowed": self.real_world_execution_allowed,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ACTAHGraph":
        expected = set(cls.__dataclass_fields__)
        unknown = set(payload) - expected
        if unknown and not all(str(item).startswith("x_") for item in unknown):
            raise ACTAHContractError(f"unknown ACTAH graph fields: {sorted(unknown)}")
        missing = expected - set(payload)
        if missing:
            raise ACTAHContractError(f"missing ACTAH graph fields: {sorted(missing)}")
        return cls(
            graph_id=str(payload["graph_id"]),
            scene_id=str(payload["scene_id"]),
            incident_id=str(payload["incident_id"]),
            plan_id=str(payload["plan_id"]),
            plan_version_id=str(payload["plan_version_id"]),
            snapshot_id=payload["snapshot_id"],
            catalog_action_ids=tuple(
                str(item) for item in payload["catalog_action_ids"]
            ),
            nodes=tuple(ACTAHNode.from_dict(item) for item in payload["nodes"]),
            hyperedges=tuple(
                ACTAHHyperedge.from_dict(item) for item in payload["hyperedges"]
            ),
            plan_version_lineage=tuple(
                tuple(str(value) for value in item)
                for item in payload["plan_version_lineage"]
            ),
            certificate_lineage=tuple(
                tuple(str(value) for value in item)
                for item in payload["certificate_lineage"]
            ),
            graph_completeness_status=GraphCompletenessStatus(
                payload["graph_completeness_status"]
            ),
            completeness=ACTAHCompletenessReport.from_dict(payload["completeness"]),
            schema_version=str(payload["schema_version"]),
            graph_version=str(payload["graph_version"]),
            created_at=str(payload["created_at"]),
            source_bundle_hash=str(payload["source_bundle_hash"]),
            real_world_execution_allowed=bool(payload["real_world_execution_allowed"]),
        )

    def to_json(self) -> str:
        return canonical_json(self.to_dict())

    @classmethod
    def from_json(cls, value: str) -> "ACTAHGraph":
        import json

        try:
            payload = json.loads(value)
        except (TypeError, json.JSONDecodeError) as exc:
            raise ACTAHContractError("malformed ACTAH JSON") from exc
        if not isinstance(payload, dict):
            raise ACTAHContractError("ACTAH JSON root must be an object")
        return cls.from_dict(payload)


__all__ = [
    "ACTAHCompletenessReport",
    "ACTAHGraph",
    "COMPLETENESS_SCHEMA_VERSION",
    "GRAPH_SCHEMA_VERSION",
    "GRAPH_VERSION",
]
