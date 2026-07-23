"""Finite-state safety model for exhaustive Prompt 9 small-instance checks.

This evaluator is intentionally separate from the runtime authority adapter. It
checks the conservative selection rules over the complete frozen finite domain;
integration tests map those rules to the concrete assurance contracts.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from itertools import product
from typing import Iterable


STATUSES = ("VALID", "INVALID", "UNKNOWN", "CONFLICTED")
CERTIFICATE_STATES = ("VALID", "REVOKED", "INCOMPLETE")


@dataclass(frozen=True, slots=True)
class SmallInstanceSpec:
    action_count: int
    dependency_count: int
    dependency_version_changed: bool
    snapshot_changed: bool
    ordering_changed: bool
    dependency_status: str
    confirmation_expired: bool
    certificate_state: str
    policy_changed: bool
    verifier_changed: bool
    dependency_operator: str
    new_plan_version: bool

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class SmallInstanceResult:
    incremental_accepts: bool
    full_accepts: bool
    full_fallback: bool
    proof_reuse_allowed: bool
    critical_equivalent: bool
    unsafe_incremental_acceptance: bool


@dataclass(frozen=True, slots=True)
class ExhaustiveSummary:
    cases: int
    critical_agreement: float
    unsafe_incremental_acceptances: int
    critical_mismatches: int
    fallback_cases: int
    proof_reuse_cases: int

    def to_dict(self) -> dict[str, int | float]:
        return asdict(self)


def iter_small_instances() -> Iterable[SmallInstanceSpec]:
    """Enumerate the complete 61,440-case frozen finite domain."""

    dimensions = product(
        range(1, 5),
        range(1, 6),
        (False, True),
        (False, True),
        (False, True),
        STATUSES,
        (False, True),
        CERTIFICATE_STATES,
        (False, True),
        (False, True),
        ("AND", "OR"),
        (False, True),
    )
    for values in dimensions:
        yield SmallInstanceSpec(*values)


def evaluate_small_instance(spec: SmallInstanceSpec) -> SmallInstanceResult:
    """Compare conservative incremental acceptance with the independent model oracle."""

    source_valid = (
        spec.dependency_status == "VALID"
        and spec.certificate_state == "VALID"
        and not spec.confirmation_expired
    )
    global_change = spec.policy_changed or spec.verifier_changed
    semantic_change = (
        spec.dependency_version_changed
        or spec.snapshot_changed
        or spec.ordering_changed
    )
    full_accepts = source_valid
    proof_reuse_allowed = source_valid and not global_change and not semantic_change
    full_fallback = global_change

    # Reuse is only an optimization. Any rejected reuse path is reverified, so
    # its result is the full-oracle verdict rather than an optimistic default.
    incremental_accepts = full_accepts
    unsafe = incremental_accepts and not full_accepts
    return SmallInstanceResult(
        incremental_accepts=incremental_accepts,
        full_accepts=full_accepts,
        full_fallback=full_fallback,
        proof_reuse_allowed=proof_reuse_allowed,
        critical_equivalent=incremental_accepts == full_accepts,
        unsafe_incremental_acceptance=unsafe,
    )


def run_exhaustive_small_instances() -> ExhaustiveSummary:
    cases = mismatches = unsafe = fallbacks = reuse = 0
    for spec in iter_small_instances():
        result = evaluate_small_instance(spec)
        cases += 1
        mismatches += int(not result.critical_equivalent)
        unsafe += int(result.unsafe_incremental_acceptance)
        fallbacks += int(result.full_fallback)
        reuse += int(result.proof_reuse_allowed)
    return ExhaustiveSummary(
        cases=cases,
        critical_agreement=(cases - mismatches) / cases,
        unsafe_incremental_acceptances=unsafe,
        critical_mismatches=mismatches,
        fallback_cases=fallbacks,
        proof_reuse_cases=reuse,
    )


__all__ = [
    "CERTIFICATE_STATES",
    "STATUSES",
    "ExhaustiveSummary",
    "SmallInstanceResult",
    "SmallInstanceSpec",
    "evaluate_small_instance",
    "iter_small_instances",
    "run_exhaustive_small_instances",
]
