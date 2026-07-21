"""Multidimensional Incremental-Full Equivalence comparison."""

from __future__ import annotations

from typing import Mapping

from ..contracts.common import stable_hash
from .contracts import (
    EquivalenceResult,
    FullVerificationResult,
    IncrementalVerificationResult,
)


_RANK = {
    "INVALID": 0,
    "CONFLICTED": 1,
    "UNKNOWN": 1,
    "RECHECK_REQUIRED": 1,
    "VALID": 2,
    "VERIFIED": 2,
    "PASSED": 2,
    "approved": 2,
    "approved_with_confirmation": 2,
    "human_confirmed": 2,
    "human_confirmation_not_required": 2,
    "released": 2,
    "released_with_disclosures": 2,
}


def _mismatches(
    incremental: Mapping[str, str], full: Mapping[str, str]
) -> dict[str, dict[str, str | None]]:
    return {
        item: {
            "incremental": incremental.get(item),
            "full": full.get(item),
        }
        for item in sorted(set(incremental) | set(full))
        if incremental.get(item) != full.get(item)
    }


def _unsafe_values(incremental: Mapping[str, str], full: Mapping[str, str]) -> bool:
    return any(
        _RANK.get(incremental.get(item, "UNKNOWN"), 1)
        > _RANK.get(full.get(item, "UNKNOWN"), 1)
        for item in set(incremental) | set(full)
    )


def _more_conservative(incremental: Mapping[str, str], full: Mapping[str, str]) -> bool:
    return any(
        _RANK.get(incremental.get(item, "UNKNOWN"), 1)
        < _RANK.get(full.get(item, "UNKNOWN"), 1)
        for item in set(incremental) | set(full)
    )


class IncrementalFullEquivalenceChecker:
    def compare(
        self,
        *,
        incremental_result: IncrementalVerificationResult,
        full_result: FullVerificationResult,
    ) -> EquivalenceResult:
        actions = _mismatches(
            incremental_result.action_verdicts, full_result.action_verdicts
        )
        obligations = _mismatches(
            incremental_result.obligation_verdicts, full_result.obligation_verdicts
        )
        dependencies = _mismatches(
            incremental_result.dependency_verdicts, full_result.dependency_verdicts
        )
        certificates = _mismatches(
            incremental_result.certificate_validity, full_result.certificate_validity
        )
        safety_mismatch = incremental_result.safety_status != full_result.safety_status
        hitl_mismatch = incremental_result.hitl_status != full_result.hitl_status
        final_gate_mismatch = (
            incremental_result.final_gate_status != full_result.final_gate_status
        )
        release_mismatch = (
            incremental_result.release_eligibility != full_result.release_eligibility
        )
        escp_mismatch = incremental_result.escp_status != full_result.escp_status
        verdict_mismatch = (
            incremental_result.incremental_verdict != full_result.full_verdict
        )
        unsafe = bool(
            incremental_result.release_eligibility
            and not full_result.release_eligibility
            or _unsafe_values(
                incremental_result.action_verdicts, full_result.action_verdicts
            )
            or _unsafe_values(
                incremental_result.obligation_verdicts,
                full_result.obligation_verdicts,
            )
            or _unsafe_values(
                incremental_result.dependency_verdicts,
                full_result.dependency_verdicts,
            )
            or _unsafe_values(
                incremental_result.certificate_validity,
                full_result.certificate_validity,
            )
            or _RANK.get(incremental_result.safety_status, 1)
            > _RANK.get(full_result.safety_status, 1)
            or _RANK.get(incremental_result.hitl_status, 1)
            > _RANK.get(full_result.hitl_status, 1)
            or _RANK.get(incremental_result.final_gate_status, 1)
            > _RANK.get(full_result.final_gate_status, 1)
        )
        conservative = bool(
            not unsafe
            and (
                not incremental_result.release_eligibility
                and full_result.release_eligibility
                or _more_conservative(
                    incremental_result.action_verdicts, full_result.action_verdicts
                )
                or _more_conservative(
                    incremental_result.obligation_verdicts,
                    full_result.obligation_verdicts,
                )
                or _more_conservative(
                    incremental_result.dependency_verdicts,
                    full_result.dependency_verdicts,
                )
            )
        )
        equivalent = not any(
            (
                actions,
                obligations,
                dependencies,
                certificates,
                safety_mismatch,
                hitl_mismatch,
                final_gate_mismatch,
                release_mismatch,
                escp_mismatch,
                verdict_mismatch,
            )
        )
        critical_equivalent = bool(equivalent or conservative)
        reasons = set()
        if actions:
            reasons.add("ACTION_VERDICT_MISMATCH")
        if obligations:
            reasons.add("OBLIGATION_VERDICT_MISMATCH")
        if dependencies:
            reasons.add("DEPENDENCY_VERDICT_MISMATCH")
        if certificates:
            reasons.add("CERTIFICATE_VALIDITY_MISMATCH")
        if escp_mismatch:
            reasons.add("ESCP_MISMATCH")
        if safety_mismatch:
            reasons.add("SAFETY_MISMATCH")
        if hitl_mismatch:
            reasons.add("HITL_MISMATCH")
        if final_gate_mismatch:
            reasons.add("FINAL_GATE_MISMATCH")
        if release_mismatch:
            reasons.add("RELEASE_MISMATCH")
        if verdict_mismatch:
            reasons.add("OVERALL_VERDICT_MISMATCH")
        if unsafe:
            reasons.add("UNSAFE_INCREMENTAL_ACCEPTANCE")
        if conservative:
            reasons.add("INCREMENTAL_MORE_CONSERVATIVE")
        core = {
            "incremental_run_id": incremental_result.run_id,
            "full_run_id": full_result.run_id,
            "equivalent": equivalent,
            "critical_verdict_equivalent": critical_equivalent,
            "action_verdict_mismatches": actions,
            "obligation_mismatches": obligations,
            "dependency_mismatches": dependencies,
            "safety_mismatch": safety_mismatch,
            "hitl_mismatch": hitl_mismatch,
            "final_gate_mismatch": final_gate_mismatch,
            "release_mismatch": release_mismatch,
            "certificate_mismatches": certificates,
            "incremental_more_conservative": conservative,
            "unsafe_incremental_acceptance": unsafe,
            "reason_codes": tuple(sorted(reasons)),
            "schema_version": "a-cham-incremental-full-equivalence-v1",
        }
        payload = {**core, "equivalence_hash": ""}
        payload["equivalence_hash"] = stable_hash(
            {key: value for key, value in payload.items() if key != "equivalence_hash"}
        )
        return EquivalenceResult(**payload)


__all__ = ["IncrementalFullEquivalenceChecker"]
