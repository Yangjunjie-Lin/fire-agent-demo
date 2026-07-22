"""Single four-valued truth-table implementation for every ACTAH consumer."""

from __future__ import annotations

from collections.abc import Iterable

from .enums import AssuranceStatus, LogicalOperator
from .errors import ACTAHContractError


def _statuses(values: Iterable[AssuranceStatus | str]) -> tuple[AssuranceStatus, ...]:
    result = tuple(AssuranceStatus(value) for value in values)
    if not result:
        raise ACTAHContractError("logical evaluation requires at least one status")
    return result


def evaluate_four_valued_logic(
    operator: LogicalOperator | str,
    values: Iterable[AssuranceStatus | str],
    *,
    threshold_k: int | None = None,
) -> AssuranceStatus:
    """Evaluate the frozen A-CHAM v1 lattice without authority side effects."""

    op = LogicalOperator(operator)
    statuses = _statuses(values)
    valid = statuses.count(AssuranceStatus.VALID)
    invalid = statuses.count(AssuranceStatus.INVALID)
    unknown = statuses.count(AssuranceStatus.UNKNOWN)
    conflicted = statuses.count(AssuranceStatus.CONFLICTED)

    if op in {LogicalOperator.AND, LogicalOperator.NONE}:
        if invalid:
            return AssuranceStatus.INVALID
        if conflicted:
            return AssuranceStatus.CONFLICTED
        if unknown:
            return AssuranceStatus.UNKNOWN
        return AssuranceStatus.VALID

    if op is LogicalOperator.OR:
        if valid:
            return AssuranceStatus.VALID
        if invalid == len(statuses):
            return AssuranceStatus.INVALID
        if conflicted:
            return AssuranceStatus.CONFLICTED
        return AssuranceStatus.UNKNOWN

    if op is LogicalOperator.NOT:
        if len(statuses) != 1:
            raise ACTAHContractError("NOT requires exactly one status")
        return {
            AssuranceStatus.VALID: AssuranceStatus.INVALID,
            AssuranceStatus.INVALID: AssuranceStatus.VALID,
            AssuranceStatus.UNKNOWN: AssuranceStatus.UNKNOWN,
            AssuranceStatus.CONFLICTED: AssuranceStatus.CONFLICTED,
        }[statuses[0]]

    if op is LogicalOperator.THRESHOLD:
        if threshold_k is None or not 1 <= threshold_k <= len(statuses):
            raise ACTAHContractError("THRESHOLD requires 1 <= k <= n")
        if valid >= threshold_k:
            return AssuranceStatus.VALID
        if valid + unknown + conflicted < threshold_k:
            return AssuranceStatus.INVALID
        if conflicted:
            return AssuranceStatus.CONFLICTED
        return AssuranceStatus.UNKNOWN

    raise ACTAHContractError(f"unsupported logical operator: {op.value}")


def safety_release_permitted(status: AssuranceStatus | str) -> bool:
    """UNKNOWN and CONFLICTED are deliberately fail-closed."""

    return AssuranceStatus(status) is AssuranceStatus.VALID


__all__ = ["evaluate_four_valued_logic", "safety_release_permitted"]
