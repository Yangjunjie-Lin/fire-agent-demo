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
    evaluate_four_valued_logic,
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
    del is_hard
    status = evaluate_four_valued_logic(operator, statuses.values())
    decisive = {
        AssuranceStatus.VALID: valid,
        AssuranceStatus.INVALID: invalid,
        AssuranceStatus.UNKNOWN: unknown,
        AssuranceStatus.CONFLICTED: conflicted,
    }[status]
    remaining = valid if operator is LogicalOperator.OR and status is AssuranceStatus.VALID else ()
    failed = invalid if status is AssuranceStatus.INVALID else ()
    reason = f"{operator.value}_{status.value}"
    return status, decisive, remaining, failed, (reason,)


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
        spec = hyperedge.threshold_spec
        assert spec is not None
        if spec.minimum_count is not None:
            lattice_status = evaluate_four_valued_logic(
                LogicalOperator.THRESHOLD,
                members.values(),
                threshold_k=spec.minimum_count,
            )
            if lattice_status is not AssuranceStatus.VALID:
                return LogicalEvaluationResult(
                    logical_group_id=hyperedge.logical_group_id,
                    logical_operator=hyperedge.logical_operator.value,
                    status=lattice_status.value,
                    member_statuses={
                        key: value.value for key, value in sorted(members.items())
                    },
                    decisive_members=tuple(
                        sorted(
                            key
                            for key, value in members.items()
                            if value is lattice_status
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
                    threshold_value=sum(
                        value is AssuranceStatus.VALID for value in members.values()
                    ),
                    threshold_result=False
                    if lattice_status is AssuranceStatus.INVALID
                    else None,
                    reason_codes=(f"THRESHOLD_{lattice_status.value}",),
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
