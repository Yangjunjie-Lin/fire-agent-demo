"""ACTAH compatibility and temporal semantics.

This module describes local structural semantics only. It intentionally does
not compute an affected closure or propagate an event across the graph.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Mapping

from ..contracts.common import canonical_json, parse_utc_iso
from .enums import (
    ACTAHNodeType,
    ACTAHRelationType,
    LogicalOperator,
    ThresholdOperator,
)
from .errors import ACTAHContractError


@dataclass(frozen=True, slots=True)
class ThresholdSpec:
    field: str
    operator: ThresholdOperator
    expected_value: Any
    unit: str | None
    aggregation: str | None
    minimum_count: int | None
    window_seconds: int | None

    def __post_init__(self) -> None:
        if not isinstance(self.field, str) or not self.field.strip():
            raise ACTAHContractError("threshold field must be non-empty")
        if not isinstance(self.operator, ThresholdOperator):
            try:
                object.__setattr__(self, "operator", ThresholdOperator(self.operator))
            except (TypeError, ValueError) as exc:
                raise ACTAHContractError("invalid threshold operator") from exc
        if self.unit is not None and (
            not isinstance(self.unit, str) or not self.unit.strip()
        ):
            raise ACTAHContractError("threshold unit must be non-empty when present")
        if self.aggregation is not None and self.aggregation not in {
            "SINGLE",
            "MIN",
            "MAX",
            "AVERAGE",
            "COUNT",
            "ANY",
            "ALL",
        }:
            raise ACTAHContractError("unsupported threshold aggregation")
        if self.minimum_count is not None and (
            not isinstance(self.minimum_count, int) or self.minimum_count < 1
        ):
            raise ACTAHContractError("threshold minimum_count must be positive")
        if self.window_seconds is not None and (
            not isinstance(self.window_seconds, int) or self.window_seconds < 0
        ):
            raise ACTAHContractError("threshold window_seconds must be non-negative")
        try:
            canonical_json(self.expected_value)
        except Exception as exc:
            raise ACTAHContractError("threshold expected_value must be JSON") from exc

    def to_dict(self) -> dict[str, Any]:
        return {
            "field": self.field,
            "operator": self.operator.value,
            "expected_value": self.expected_value,
            "unit": self.unit,
            "aggregation": self.aggregation,
            "minimum_count": self.minimum_count,
            "window_seconds": self.window_seconds,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ThresholdSpec":
        expected = {
            "field",
            "operator",
            "expected_value",
            "unit",
            "aggregation",
            "minimum_count",
            "window_seconds",
        }
        unknown = set(payload) - expected
        if unknown:
            raise ACTAHContractError(f"unknown threshold fields: {sorted(unknown)}")
        missing = expected - set(payload)
        if missing:
            raise ACTAHContractError(f"missing threshold fields: {sorted(missing)}")
        return cls(
            field=str(payload["field"]),
            operator=ThresholdOperator(payload["operator"]),
            expected_value=payload["expected_value"],
            unit=payload["unit"],
            aggregation=payload["aggregation"],
            minimum_count=payload["minimum_count"],
            window_seconds=payload["window_seconds"],
        )


@dataclass(frozen=True, slots=True)
class RelationCompatibility:
    source_types: frozenset[ACTAHNodeType]
    target_types: frozenset[ACTAHNodeType]
    allow_hard: bool = True
    allow_logical_group: bool = True
    allow_temporal: bool = True
    allow_cross_plan_version: bool = False
    allow_certificate_dependency: bool = False


_N = ACTAHNodeType
_R = ACTAHRelationType
_ALL_DEPENDENCY_TARGETS = frozenset(
    {
        _N.ACTION,
        _N.PLAN_STEP,
        _N.SAFETY_OBLIGATION,
        _N.RULE,
        _N.EVIDENCE,
        _N.DYNAMIC_STATE,
        _N.PRECONDITION,
        _N.HUMAN_CONFIRMATION,
        _N.RESOURCE_VERSION,
        _N.RELEASE_OBLIGATION,
        _N.ASSURANCE_CERTIFICATE,
    }
)

RELATION_COMPATIBILITY: dict[ACTAHRelationType, RelationCompatibility] = {
    _R.SUPPORTS: RelationCompatibility(
        frozenset(
            {
                _N.RULE,
                _N.EVIDENCE,
                _N.DYNAMIC_STATE,
                _N.PRECONDITION,
                _N.HUMAN_CONFIRMATION,
                _N.RESOURCE_VERSION,
                _N.SAFETY_OBLIGATION,
            }
        ),
        frozenset(
            {
                _N.ACTION,
                _N.PLAN_STEP,
                _N.PRECONDITION,
                _N.SAFETY_OBLIGATION,
                _N.ASSURANCE_CERTIFICATE,
            }
        ),
        allow_certificate_dependency=True,
    ),
    _R.REQUIRES: RelationCompatibility(
        frozenset(
            {
                _N.RULE,
                _N.PRECONDITION,
                _N.SAFETY_OBLIGATION,
                _N.RELEASE_OBLIGATION,
                _N.RESOURCE_VERSION,
            }
        ),
        frozenset(
            {_N.ACTION, _N.PLAN_STEP, _N.ASSURANCE_CERTIFICATE, _N.RELEASE_OBLIGATION}
        ),
        allow_certificate_dependency=True,
    ),
    _R.SATISFIES: RelationCompatibility(
        frozenset({_N.DYNAMIC_STATE, _N.EVIDENCE, _N.RULE}),
        frozenset({_N.PRECONDITION, _N.ACTION, _N.SAFETY_OBLIGATION}),
    ),
    _R.ENABLES: RelationCompatibility(
        frozenset(
            {_N.ACTION, _N.PLAN_STEP, _N.DYNAMIC_STATE, _N.PRECONDITION, _N.RULE}
        ),
        frozenset({_N.ACTION, _N.PLAN_STEP, _N.PRECONDITION}),
    ),
    _R.CONTRADICTS: RelationCompatibility(
        frozenset(
            {_N.RULE, _N.EVIDENCE, _N.DYNAMIC_STATE, _N.EVENT, _N.SAFETY_OBLIGATION}
        ),
        frozenset(
            {
                _N.RULE,
                _N.EVIDENCE,
                _N.DYNAMIC_STATE,
                _N.PRECONDITION,
                _N.ACTION,
                _N.SAFETY_OBLIGATION,
            }
        ),
    ),
    _R.BLOCKS: RelationCompatibility(
        frozenset(
            {
                _N.RULE,
                _N.EVIDENCE,
                _N.DYNAMIC_STATE,
                _N.SAFETY_OBLIGATION,
                _N.RELEASE_OBLIGATION,
                _N.PRECONDITION,
                _N.EVENT,
            }
        ),
        frozenset(
            {
                _N.ACTION,
                _N.PLAN_STEP,
                _N.PRECONDITION,
                _N.ASSURANCE_CERTIFICATE,
                _N.RELEASE_OBLIGATION,
            }
        ),
    ),
    _R.CONFIRMS: RelationCompatibility(
        frozenset({_N.HUMAN_CONFIRMATION, _N.ASSURANCE_CERTIFICATE}),
        frozenset(
            {_N.ACTION, _N.PLAN_STEP, _N.SAFETY_OBLIGATION, _N.RELEASE_OBLIGATION}
        ),
    ),
    _R.INVALIDATES: RelationCompatibility(
        frozenset({_N.EVENT}),
        frozenset(
            {
                _N.DYNAMIC_STATE,
                _N.RULE,
                _N.EVIDENCE,
                _N.HUMAN_CONFIRMATION,
                _N.ASSURANCE_CERTIFICATE,
                _N.PRECONDITION,
            }
        ),
        allow_certificate_dependency=True,
    ),
    _R.DEPENDS_ON: RelationCompatibility(
        frozenset(
            {
                _N.ACTION,
                _N.PLAN_STEP,
                _N.ASSURANCE_CERTIFICATE,
                _N.RESOURCE_VERSION,
                _N.RELEASE_OBLIGATION,
            }
        ),
        _ALL_DEPENDENCY_TARGETS | {_N.ASSURANCE_CERTIFICATE},
        allow_certificate_dependency=True,
    ),
    _R.JUSTIFIES: RelationCompatibility(
        frozenset({_N.RULE, _N.EVIDENCE, _N.DYNAMIC_STATE, _N.PRECONDITION}),
        frozenset({_N.ACTION, _N.PLAN_STEP, _N.SAFETY_OBLIGATION}),
    ),
    _R.CERTIFIES: RelationCompatibility(
        frozenset({_N.ASSURANCE_CERTIFICATE}),
        frozenset({_N.ACTION, _N.PLAN_STEP, _N.RELEASE_OBLIGATION}),
        allow_certificate_dependency=True,
    ),
}

LOGICAL_RELATIONS = frozenset(
    {
        _R.SUPPORTS,
        _R.REQUIRES,
        _R.SATISFIES,
        _R.ENABLES,
        _R.CONTRADICTS,
        _R.BLOCKS,
        _R.CONFIRMS,
        _R.DEPENDS_ON,
        _R.JUSTIFIES,
        _R.CERTIFIES,
    }
)


def relation_is_compatible(
    relation: ACTAHRelationType,
    source_type: ACTAHNodeType,
    target_type: ACTAHNodeType,
) -> bool:
    rule = RELATION_COMPATIBILITY.get(relation)
    return bool(
        rule and source_type in rule.source_types and target_type in rule.target_types
    )


def logical_operator_is_compatible(
    operator: LogicalOperator, relation: ACTAHRelationType
) -> bool:
    if operator is LogicalOperator.NONE:
        return True
    if operator is LogicalOperator.NOT:
        return relation in {_R.BLOCKS, _R.CONTRADICTS, _R.INVALIDATES}
    if operator is LogicalOperator.THRESHOLD:
        return relation in {_R.SUPPORTS, _R.SATISFIES, _R.REQUIRES, _R.CONFIRMS}
    return relation in LOGICAL_RELATIONS


def is_temporally_valid(value: Any, at_time: datetime | str) -> bool:
    now = parse_utc_iso(at_time) if isinstance(at_time, str) else at_time
    if now.tzinfo is None:
        raise ACTAHContractError("at_time must be timezone-aware")
    now = now.astimezone(timezone.utc)
    start = getattr(value, "valid_from", None)
    end = getattr(value, "valid_until", None)
    if start is not None and parse_utc_iso(start) > now:
        return False
    return not (end is not None and now >= parse_utc_iso(end))


def is_expired(value: Any, at_time: datetime | str) -> bool:
    end = getattr(value, "valid_until", None)
    if end is None:
        return False
    now = parse_utc_iso(at_time) if isinstance(at_time, str) else at_time
    if now.tzinfo is None:
        raise ACTAHContractError("at_time must be timezone-aware")
    return now.astimezone(timezone.utc) >= parse_utc_iso(end)


def overlaps_interval(left: Any, right: Any) -> bool:
    left_start = getattr(left, "valid_from", None)
    left_end = getattr(left, "valid_until", None)
    right_start = getattr(right, "valid_from", None)
    right_end = getattr(right, "valid_until", None)
    starts = [
        parse_utc_iso(item) for item in (left_start, right_start) if item is not None
    ]
    ends = [parse_utc_iso(item) for item in (left_end, right_end) if item is not None]
    latest_start = max(starts) if starts else datetime.min.replace(tzinfo=timezone.utc)
    earliest_end = min(ends) if ends else datetime.max.replace(tzinfo=timezone.utc)
    return latest_start < earliest_end


def is_version_compatible(
    left_plan_version_id: str | None,
    right_plan_version_id: str | None,
    *,
    allow_cross_plan_version: bool = False,
) -> bool:
    if allow_cross_plan_version:
        return True
    return (
        left_plan_version_id is None
        or right_plan_version_id is None
        or left_plan_version_id == right_plan_version_id
    )


def authority_for_source(value: str | None, node_type: ACTAHNodeType) -> str:
    text = str(value or "").lower()
    if (
        node_type is ACTAHNodeType.HUMAN_CONFIRMATION
        or "human" in text
        or "hitl" in text
    ):
        return "HITL_AUTHORITY"
    if (
        node_type is ACTAHNodeType.ASSURANCE_CERTIFICATE
        or "safety" in text
        or "certificate" in text
    ):
        return "SAFETY_AUTHORITY"
    if (
        node_type is ACTAHNodeType.RELEASE_OBLIGATION
        or "final" in text
        or "release" in text
    ):
        return "FINAL_GATE_AUTHORITY"
    if node_type is ACTAHNodeType.RULE or "rule" in text:
        return "RULE_AUTHORITY"
    if node_type is ACTAHNodeType.EVIDENCE or "evidence" in text:
        return "EVIDENCE_SOURCE"
    if node_type is ACTAHNodeType.DYNAMIC_STATE or "state" in text:
        return "STATE_SOURCE"
    if "escp" in text or "plan" in text:
        return "ESCP_VERIFIED"
    return "SYSTEM_DERIVED"


__all__ = [
    "LOGICAL_RELATIONS",
    "RELATION_COMPATIBILITY",
    "RelationCompatibility",
    "ThresholdSpec",
    "authority_for_source",
    "is_expired",
    "is_temporally_valid",
    "is_version_compatible",
    "logical_operator_is_compatible",
    "overlaps_interval",
    "relation_is_compatible",
]
