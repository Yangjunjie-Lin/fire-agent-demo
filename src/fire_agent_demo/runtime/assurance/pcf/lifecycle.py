"""Closed commitment lifecycle state machine."""

from __future__ import annotations

from dataclasses import replace

from .commitments import ProofCommitment
from .enums import CommitmentLifecycle
from .errors import PCFLifecycleError


ALLOWED_TRANSITIONS = frozenset(
    {
        (CommitmentLifecycle.MUTABLE, CommitmentLifecycle.BOUND),
        (CommitmentLifecycle.BOUND, CommitmentLifecycle.CONSUMED),
        (CommitmentLifecycle.BOUND, CommitmentLifecycle.DISCHARGED),
        (CommitmentLifecycle.CONSUMED, CommitmentLifecycle.DISCHARGED),
    }
)


def can_transition(
    source: CommitmentLifecycle | str, target: CommitmentLifecycle | str
) -> bool:
    try:
        pair = (CommitmentLifecycle(source), CommitmentLifecycle(target))
    except ValueError:
        return False
    return pair in ALLOWED_TRANSITIONS


def transition_commitment(
    commitment: ProofCommitment,
    target: CommitmentLifecycle | str,
    *,
    consumed_fields: tuple[str, ...] | None = None,
    discharged_fields: tuple[str, ...] | None = None,
) -> ProofCommitment:
    """Apply one explicit transition; never infer rebind or resurrection."""

    if commitment.lifecycle is None:
        raise PCFLifecycleError("unknown lifecycle cannot be transitioned")
    try:
        target_state = CommitmentLifecycle(target)
    except ValueError as exc:
        raise PCFLifecycleError(f"unknown lifecycle target: {target!r}") from exc
    if not can_transition(commitment.lifecycle, target_state):
        raise PCFLifecycleError(
            f"illegal lifecycle transition: {commitment.lifecycle.value} -> {target_state.value}"
        )
    values: dict[str, object] = {"lifecycle": target_state}
    if target_state is CommitmentLifecycle.BOUND:
        values.update(
            mutable_fields=(),
            bound_fields=tuple(sorted(set(commitment.bound_fields) | set(commitment.mutable_fields))),
            future_mutable_fields=(),
        )
    elif target_state is CommitmentLifecycle.CONSUMED:
        selected = consumed_fields or commitment.bound_fields
        if not selected or not set(selected) <= set(commitment.bound_fields):
            raise PCFLifecycleError("consumed_fields must be a non-empty subset of bound_fields")
        values.update(
            bound_fields=tuple(sorted(set(commitment.bound_fields) - set(selected))),
            consumed_fields=tuple(sorted(set(commitment.consumed_fields) | set(selected))),
        )
    else:
        available = set(commitment.bound_fields) | set(commitment.consumed_fields)
        selected = discharged_fields or tuple(sorted(available))
        if not selected or not set(selected) <= available:
            raise PCFLifecycleError(
                "discharged_fields must be a non-empty subset of bound or consumed fields"
            )
        values.update(
            bound_fields=tuple(sorted(set(commitment.bound_fields) - set(selected))),
            consumed_fields=tuple(sorted(set(commitment.consumed_fields) - set(selected))),
            discharged_fields=tuple(
                sorted(set(commitment.discharged_fields) | set(selected))
            ),
            future_readable_fields=tuple(
                sorted(set(commitment.future_readable_fields) - set(selected))
            ),
        )
    return replace(commitment, **values)


__all__ = ["ALLOWED_TRANSITIONS", "can_transition", "transition_commitment"]
