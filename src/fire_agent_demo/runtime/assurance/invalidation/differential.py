"""Incremental-versus-full critical verdict comparison."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from ..contracts.common import stable_hash
from .contracts import InvalidationPropagationResult
from .oracle import FullVerificationResult


@dataclass(frozen=True, slots=True)
class DifferentialResult:
    incremental_propagation_hash: str
    full_verification_hash: str
    invalid_dependency_match: bool
    unknown_dependency_match: bool
    conflicted_dependency_match: bool
    critical_dependency_match: bool
    affected_action_match: bool
    affected_plan_step_match: bool
    certificate_disposition_match: bool
    release_match: bool
    hard_block_match: bool
    unsafe_preservation_ids: tuple[str, ...]
    stale_certificate_survival_ids: tuple[str, ...]
    critical_verdict_mismatch_count: int
    incremental_full_agreement: bool
    difference: dict[str, Any]
    comparison_hash: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def compare_incremental_to_full(
    incremental: InvalidationPropagationResult,
    full: FullVerificationResult,
) -> DifferentialResult:
    incremental_invalid = set(incremental.invalidated_dependency_ids)
    full_invalid = set(full.invalid_dependency_ids)
    incremental_steps = set(incremental.affected_plan_step_ids) | set(
        incremental.affected_downstream_step_ids
    )
    unsafe = tuple(
        sorted(
            certificate_id
            for certificate_id, disposition in full.certificate_dispositions.items()
            if disposition in {"REVOKE", "RECHECK_REQUIRED"}
            and incremental.certificate_dispositions.get(certificate_id) == "PRESERVE"
        )
    )
    stale = tuple(
        sorted(
            certificate_id
            for certificate_id in unsafe
            if certificate_id in incremental.preservable_certificate_ids
        )
    )
    checks = {
        "invalid_dependency_match": incremental_invalid == full_invalid,
        "unknown_dependency_match": set(incremental.unknown_dependency_ids)
        == set(full.unknown_dependency_ids),
        "conflicted_dependency_match": set(incremental.conflicted_dependency_ids)
        == set(full.conflicted_dependency_ids),
        "critical_dependency_match": (
            set(incremental.direct_invalidation_result.critical_matches)
            & (
                set(incremental.invalidated_dependency_ids)
                | set(incremental.unknown_dependency_ids)
                | set(incremental.conflicted_dependency_ids)
            )
        )
        == set(full.critical_dependency_ids),
        "affected_action_match": set(incremental.affected_action_ids)
        == set(full.affected_action_ids),
        "affected_plan_step_match": incremental_steps
        == set(full.affected_plan_step_ids),
        "certificate_disposition_match": incremental.certificate_dispositions
        == full.certificate_dispositions,
        "release_match": incremental.plan_release_eligibility_after
        == full.release_eligibility,
        "hard_block_match": incremental.hard_block_detected == full.hard_block_detected,
    }
    critical_mismatch = sum(not value for value in checks.values())
    difference = {
        "incremental_invalid_dependencies": sorted(incremental_invalid),
        "full_invalid_dependencies": sorted(full_invalid),
        "incremental_unknown_dependencies": list(incremental.unknown_dependency_ids),
        "full_unknown_dependencies": list(full.unknown_dependency_ids),
        "incremental_conflicted_dependencies": list(
            incremental.conflicted_dependency_ids
        ),
        "full_conflicted_dependencies": list(full.conflicted_dependency_ids),
        "incremental_critical_dependencies": sorted(
            set(incremental.direct_invalidation_result.critical_matches)
            & (
                set(incremental.invalidated_dependency_ids)
                | set(incremental.unknown_dependency_ids)
                | set(incremental.conflicted_dependency_ids)
            )
        ),
        "full_critical_dependencies": list(full.critical_dependency_ids),
        "incremental_hard_block_dependencies": list(
            incremental.direct_invalidation_result.hard_block_matches
            if incremental.hard_block_detected
            else ()
        ),
        "full_hard_block_dependencies": list(full.hard_block_dependency_ids),
        "incremental_actions": list(incremental.affected_action_ids),
        "full_actions": list(full.affected_action_ids),
        "incremental_steps": sorted(incremental_steps),
        "full_steps": list(full.affected_plan_step_ids),
        "incremental_certificates": incremental.certificate_dispositions,
        "full_certificates": full.certificate_dispositions,
        "incremental_release": incremental.plan_release_eligibility_after,
        "full_release": full.release_eligibility,
    }
    body = {
        "incremental_propagation_hash": incremental.propagation_hash,
        "full_verification_hash": full.result_hash,
        **checks,
        "unsafe_preservation_ids": unsafe,
        "stale_certificate_survival_ids": stale,
        "critical_verdict_mismatch_count": critical_mismatch,
        "incremental_full_agreement": not critical_mismatch and not unsafe,
        "difference": difference,
        "comparison_hash": "",
    }
    body["comparison_hash"] = stable_hash(
        {key: value for key, value in body.items() if key != "comparison_hash"}
    )
    return DifferentialResult(**body)


__all__ = ["DifferentialResult", "compare_incremental_to_full"]
