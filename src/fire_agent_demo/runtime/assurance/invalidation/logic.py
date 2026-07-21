"""Deterministic AND/OR/NOT/THRESHOLD evaluation over ACTAH members."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ..graph import (
    ACTAHGraph,
    ACTAHHyperedge,
    AssuranceStatus,
    LogicalOperator,
    ThresholdOperator,
)
from .contracts import LogicalEvaluationResult


def _aggregate_status(
    operator: LogicalOperator,
    statuses: Mapping[str, AssuranceStatus],
    *,
    is_hard: bool,
) -> tuple[
    AssuranceStatus, tuple[str, ...], tuple[str, ...], tuple[str, ...], tuple[str, ...]
]:
    invalid = tuple(
        sorted(
            key for key, value in statuses.items() if value is AssuranceStatus.INVALID
        )
    )
    conflicted = tuple(
        sorted(
            key
            for key, value in statuses.items()
            if value is AssuranceStatus.CONFLICTED
        )
    )
    unknown = tuple(
        sorted(
            key for key, value in statuses.items() if value is AssuranceStatus.UNKNOWN
        )
    )
    valid = tuple(
        sorted(key for key, value in statuses.items() if value is AssuranceStatus.VALID)
    )
    reasons: list[str] = []
    if operator is LogicalOperator.OR:
        if valid:
            return AssuranceStatus.VALID, valid, valid, (), ("OR_VALID_ALTERNATIVE",)
        if conflicted:
            return (
                AssuranceStatus.CONFLICTED,
                conflicted,
                (),
                (),
                ("OR_CONFLICTED_NO_VALID",),
            )
        if unknown:
            return AssuranceStatus.UNKNOWN, unknown, (), (), ("OR_UNKNOWN_NO_VALID",)
        return AssuranceStatus.INVALID, invalid, (), invalid, ("OR_ALL_INVALID",)
    if operator is LogicalOperator.NOT:
        if invalid:
            return (
                AssuranceStatus.INVALID,
                invalid,
                (),
                invalid,
                ("NOT_BLOCKER_ACTIVE",),
            )
        if conflicted:
            return (
                AssuranceStatus.CONFLICTED,
                conflicted,
                (),
                (),
                ("NOT_BLOCKER_CONFLICTED",),
            )
        if unknown:
            return AssuranceStatus.UNKNOWN, unknown, (), (), ("NOT_BLOCKER_UNKNOWN",)
        return AssuranceStatus.VALID, valid, valid, (), ("NOT_BLOCKER_ABSENT_EXPLICIT",)
    if not is_hard and operator is LogicalOperator.AND:
        return (
            AssuranceStatus.UNKNOWN,
            tuple(sorted(statuses)),
            (),
            (),
            ("SOFT_AND_POLICY_UNAVAILABLE",),
        )
    if invalid:
        reasons.append("AND_REQUIRED_MEMBER_INVALID")
        return AssuranceStatus.INVALID, invalid, (), invalid, tuple(reasons)
    if conflicted:
        return (
            AssuranceStatus.CONFLICTED,
            conflicted,
            (),
            (),
            ("AND_REQUIRED_MEMBER_CONFLICTED",),
        )
    if unknown:
        return (
            AssuranceStatus.UNKNOWN,
            unknown,
            (),
            (),
            ("AND_REQUIRED_MEMBER_UNKNOWN",),
        )
    return AssuranceStatus.VALID, valid, valid, (), ("AND_ALL_VALID",)


def _nested_field(payload: Mapping[str, Any], field: str) -> Any:
    current: Any = payload
    for part in field.split("."):
        if not isinstance(current, Mapping) or part not in current:
            return None
        current = current[part]
    return current


def _compare(operator: ThresholdOperator, actual: Any, expected: Any) -> bool:
    if operator is ThresholdOperator.GT:
        return actual > expected
    if operator is ThresholdOperator.GTE:
        return actual >= expected
    if operator is ThresholdOperator.LT:
        return actual < expected
    if operator is ThresholdOperator.LTE:
        return actual <= expected
    if operator is ThresholdOperator.EQ:
        return actual == expected
    if operator is ThresholdOperator.NEQ:
        return actual != expected
    if operator is ThresholdOperator.IN:
        return actual in expected
    if operator is ThresholdOperator.NOT_IN:
        return actual not in expected
    if operator in {
        ThresholdOperator.COUNT_GTE,
        ThresholdOperator.CONFIDENCE_GTE,
        ThresholdOperator.FRESHNESS_LTE,
    }:
        return (
            actual >= expected
            if operator is not ThresholdOperator.FRESHNESS_LTE
            else actual <= expected
        )
    raise ValueError(operator)


class LogicalGroupEvaluator:
    def evaluate(
        self,
        *,
        graph: ACTAHGraph,
        hyperedge: ACTAHHyperedge,
        at_time: Any,
        status_overrides: Mapping[str, str] | None = None,
        value_overrides: Mapping[str, Any] | None = None,
    ) -> LogicalEvaluationResult:
        del at_time
        status_overrides = status_overrides or {}
        value_overrides = value_overrides or {}
        members = {
            node_id: AssuranceStatus(
                status_overrides.get(node_id, graph.node_map[node_id].status.value)
            )
            for node_id in hyperedge.source_node_ids
        }
        if hyperedge.logical_operator is not LogicalOperator.THRESHOLD:
            status, decisive, remaining, failed, reasons = _aggregate_status(
                hyperedge.logical_operator
                if hyperedge.logical_operator is not LogicalOperator.NONE
                else LogicalOperator.AND,
                members,
                is_hard=hyperedge.is_hard,
            )
            return LogicalEvaluationResult(
                logical_group_id=hyperedge.logical_group_id,
                logical_operator=hyperedge.logical_operator.value,
                status=status.value,
                member_statuses={
                    key: value.value for key, value in sorted(members.items())
                },
                decisive_members=decisive,
                remaining_valid_alternatives=remaining,
                failed_required_members=failed,
                threshold_value=None,
                threshold_result=None,
                reason_codes=reasons,
            )
        if AssuranceStatus.CONFLICTED in set(members.values()):
            status = AssuranceStatus.CONFLICTED
            reasons = ("THRESHOLD_MEMBER_CONFLICTED",)
            result = None
            actual: Any = None
        elif AssuranceStatus.UNKNOWN in set(
            members.values()
        ) or AssuranceStatus.INVALID in set(members.values()):
            status = AssuranceStatus.UNKNOWN
            reasons = ("THRESHOLD_MEMBER_VALUE_UNAVAILABLE",)
            result = None
            actual = None
        else:
            spec = hyperedge.threshold_spec
            assert spec is not None
            values = []
            units = set()
            for node_id in hyperedge.source_node_ids:
                node = graph.node_map[node_id]
                value = value_overrides.get(
                    node_id, _nested_field(node.payload, spec.field)
                )
                if value is None and spec.operator is ThresholdOperator.CONFIDENCE_GTE:
                    value = node.confidence
                if value is not None:
                    values.append(value)
                unit = node.payload.get("unit")
                if unit is not None:
                    units.add(str(unit))
            if spec.unit is not None and units and units != {spec.unit}:
                status = AssuranceStatus.UNKNOWN
                reasons = ("THRESHOLD_UNIT_MISMATCH",)
                result = None
                actual = None
            elif not values:
                status = AssuranceStatus.UNKNOWN
                reasons = ("THRESHOLD_VALUE_MISSING",)
                result = None
                actual = None
            else:
                if spec.operator is ThresholdOperator.COUNT_GTE:
                    actual = len(values)
                elif spec.aggregation == "MIN":
                    actual = min(values)
                elif spec.aggregation == "MAX":
                    actual = max(values)
                elif spec.aggregation == "AVERAGE":
                    actual = sum(values) / len(values)
                elif spec.aggregation == "COUNT":
                    actual = len(values)
                elif spec.aggregation == "ALL":
                    actual = all(values)
                elif spec.aggregation == "ANY":
                    actual = any(values)
                else:
                    actual = values[0]
                try:
                    result = _compare(spec.operator, actual, spec.expected_value)
                except (TypeError, ValueError):
                    result = None
                status = (
                    AssuranceStatus.VALID
                    if result is True
                    else AssuranceStatus.INVALID
                    if result is False
                    else AssuranceStatus.UNKNOWN
                )
                reasons = (
                    "THRESHOLD_PASSED"
                    if result is True
                    else "THRESHOLD_FAILED"
                    if result is False
                    else "THRESHOLD_TYPE_MISMATCH",
                )
        return LogicalEvaluationResult(
            logical_group_id=hyperedge.logical_group_id,
            logical_operator=hyperedge.logical_operator.value,
            status=status.value,
            member_statuses={
                key: value.value for key, value in sorted(members.items())
            },
            decisive_members=tuple(
                sorted(
                    key for key, value in members.items() if value.value == status.value
                )
            ),
            remaining_valid_alternatives=(),
            failed_required_members=tuple(
                sorted(
                    key
                    for key, value in members.items()
                    if value is AssuranceStatus.INVALID
                )
            ),
            threshold_value=actual,
            threshold_result=result,
            reason_codes=reasons,
        )


__all__ = ["LogicalGroupEvaluator"]
