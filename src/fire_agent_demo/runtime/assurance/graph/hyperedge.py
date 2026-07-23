"""Strict ACTAH hyperedge contract."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from ..contracts.common import (
    parse_utc_iso,
    require_probability,
    require_text,
    stable_hash,
)
from .enums import ACTAHRelationType, AssuranceStatus, LogicalOperator
from .errors import ACTAHContractError
from .node import ACTAHProvenance
from .semantics import ThresholdSpec, logical_operator_is_compatible


HYPEREDGE_SCHEMA_VERSION = "a-cham-actah-hyperedge-v1"
ORDER_SEMANTICS = frozenset(
    {"UNORDERED", "SOURCE_ORDERED", "TARGET_ORDERED", "BOTH_ORDERED"}
)


def stable_hyperedge_id(
    source_node_ids: tuple[str, ...],
    target_node_ids: tuple[str, ...],
    relation_type: ACTAHRelationType | str,
    logical_operator: LogicalOperator | str,
    logical_group_id: str | None,
    source_record_ids: tuple[str, ...],
) -> str:
    relation = getattr(relation_type, "value", str(relation_type))
    operator = getattr(logical_operator, "value", str(logical_operator))
    unordered = operator in {"AND", "OR", "THRESHOLD"}
    payload = {
        "source_node_ids": sorted(source_node_ids)
        if unordered
        else list(source_node_ids),
        "target_node_ids": sorted(target_node_ids)
        if unordered
        else list(target_node_ids),
        "relation_type": relation,
        "logical_operator": operator,
        "logical_group_id": logical_group_id,
        "source_record_ids": sorted(source_record_ids),
    }
    return f"ACTAH_EDGE_{stable_hash(payload)[:24].upper()}"


@dataclass(frozen=True, slots=True)
class ACTAHHyperedge:
    hyperedge_id: str
    source_node_ids: tuple[str, ...]
    target_node_ids: tuple[str, ...]
    relation_type: ACTAHRelationType
    logical_operator: LogicalOperator
    logical_group_id: str | None
    threshold_spec: ThresholdSpec | None
    is_hard: bool
    criticality: float | str | None
    confidence: float | None
    authority_level: str | None
    valid_from: str | None
    valid_until: str | None
    source_version: str | None
    snapshot_id: str | None
    order_semantics: str
    provenance: ACTAHProvenance
    source_record_ids: tuple[str, ...]
    status: AssuranceStatus
    schema_version: str = HYPEREDGE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if not isinstance(self.relation_type, ACTAHRelationType):
            object.__setattr__(
                self, "relation_type", ACTAHRelationType(self.relation_type)
            )
        if not isinstance(self.logical_operator, LogicalOperator):
            object.__setattr__(
                self, "logical_operator", LogicalOperator(self.logical_operator)
            )
        if not isinstance(self.status, AssuranceStatus):
            object.__setattr__(self, "status", AssuranceStatus(self.status))
        if not self.hyperedge_id.startswith("ACTAH_EDGE_"):
            raise ACTAHContractError("hyperedge_id must be stable")
        if not self.source_node_ids or not self.target_node_ids:
            raise ACTAHContractError("hyperedge source and target cannot be empty")
        if len(set(self.source_node_ids)) != len(self.source_node_ids):
            raise ACTAHContractError("hyperedge source nodes must be unique")
        if len(set(self.target_node_ids)) != len(self.target_node_ids):
            raise ACTAHContractError("hyperedge target nodes must be unique")
        if set(self.source_node_ids) & set(self.target_node_ids):
            raise ACTAHContractError("hyperedge self-loop is not permitted")
        for value in (
            *self.source_node_ids,
            *self.target_node_ids,
            *self.source_record_ids,
        ):
            require_text(value, "hyperedge identifier")
        if self.logical_operator is LogicalOperator.NONE:
            if self.logical_group_id is not None:
                raise ACTAHContractError("NONE hyperedge cannot have logical_group_id")
            if self.threshold_spec is not None:
                raise ACTAHContractError("NONE hyperedge cannot have threshold")
        elif not self.logical_group_id:
            raise ACTAHContractError("logical hyperedge requires logical_group_id")
        if not logical_operator_is_compatible(
            self.logical_operator, self.relation_type
        ):
            raise ACTAHContractError("logical operator is incompatible with relation")
        if (
            self.logical_operator is LogicalOperator.THRESHOLD
            and self.threshold_spec is None
        ):
            raise ACTAHContractError("THRESHOLD hyperedge requires threshold_spec")
        if (
            self.logical_operator is not LogicalOperator.THRESHOLD
            and self.threshold_spec is not None
        ):
            raise ACTAHContractError(
                "only THRESHOLD hyperedges may carry threshold_spec"
            )
        if (
            self.logical_operator is LogicalOperator.OR
            and len(self.source_node_ids) < 2
        ):
            raise ACTAHContractError("OR hyperedge requires at least two sources")
        if (
            self.logical_operator is LogicalOperator.NOT
            and len(self.source_node_ids) != 1
        ):
            raise ACTAHContractError("NOT hyperedge requires exactly one source")
        if self.order_semantics not in ORDER_SEMANTICS:
            raise ACTAHContractError("unsupported order semantics")
        if self.confidence is not None:
            require_probability(self.confidence, "hyperedge.confidence")
        if isinstance(self.criticality, float) and self.criticality < 0:
            raise ACTAHContractError("hyperedge criticality must be non-negative")
        for field in ("valid_from", "valid_until"):
            value = getattr(self, field)
            if value is not None:
                parse_utc_iso(value)
        if (
            self.valid_from
            and self.valid_until
            and parse_utc_iso(self.valid_until) < parse_utc_iso(self.valid_from)
        ):
            raise ACTAHContractError("hyperedge valid_until cannot precede valid_from")
        if self.schema_version != HYPEREDGE_SCHEMA_VERSION:
            raise ACTAHContractError("unsupported ACTAH hyperedge schema")
        if not isinstance(self.provenance, ACTAHProvenance):
            raise ACTAHContractError("hyperedge provenance must be ACTAHProvenance")

    def to_dict(self) -> dict[str, Any]:
        return {
            "hyperedge_id": self.hyperedge_id,
            "source_node_ids": list(self.source_node_ids),
            "target_node_ids": list(self.target_node_ids),
            "relation_type": self.relation_type.value,
            "logical_operator": self.logical_operator.value,
            "logical_group_id": self.logical_group_id,
            "threshold_spec": self.threshold_spec.to_dict()
            if self.threshold_spec
            else None,
            "is_hard": self.is_hard,
            "criticality": self.criticality,
            "confidence": self.confidence,
            "authority_level": self.authority_level,
            "valid_from": self.valid_from,
            "valid_until": self.valid_until,
            "source_version": self.source_version,
            "snapshot_id": self.snapshot_id,
            "order_semantics": self.order_semantics,
            "provenance": self.provenance.to_dict(),
            "source_record_ids": list(self.source_record_ids),
            "status": self.status.value,
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ACTAHHyperedge":
        expected = set(cls.__dataclass_fields__)
        unknown = set(payload) - expected
        if unknown and not all(str(item).startswith("x_") for item in unknown):
            raise ACTAHContractError(
                f"unknown ACTAH hyperedge fields: {sorted(unknown)}"
            )
        threshold = payload["threshold_spec"]
        return cls(
            hyperedge_id=str(payload["hyperedge_id"]),
            source_node_ids=tuple(str(item) for item in payload["source_node_ids"]),
            target_node_ids=tuple(str(item) for item in payload["target_node_ids"]),
            relation_type=ACTAHRelationType(payload["relation_type"]),
            logical_operator=LogicalOperator(payload["logical_operator"]),
            logical_group_id=payload["logical_group_id"],
            threshold_spec=ThresholdSpec.from_dict(threshold) if threshold else None,
            is_hard=bool(payload["is_hard"]),
            criticality=payload["criticality"],
            confidence=payload["confidence"],
            authority_level=payload["authority_level"],
            valid_from=payload["valid_from"],
            valid_until=payload["valid_until"],
            source_version=payload["source_version"],
            snapshot_id=payload["snapshot_id"],
            order_semantics=str(payload["order_semantics"]),
            provenance=ACTAHProvenance.from_dict(payload["provenance"]),
            source_record_ids=tuple(str(item) for item in payload["source_record_ids"]),
            status=AssuranceStatus(payload["status"]),
            schema_version=str(payload["schema_version"]),
        )


__all__ = [
    "ACTAHHyperedge",
    "HYPEREDGE_SCHEMA_VERSION",
    "ORDER_SEMANTICS",
    "stable_hyperedge_id",
]
