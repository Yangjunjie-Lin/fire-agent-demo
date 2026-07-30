"""Independent full re-verification oracle with no cache or reuse input."""

from __future__ import annotations

from time import perf_counter

from ..contracts.common import stable_hash
from .authority import ExistingAuthorityAdapter
from .contracts import AssuranceBundle, FullVerificationResult


ORACLE_NAME = "a_cham_full_reverification_oracle"
ORACLE_VERSION = "1.0.0"


class FullVerificationOracle:
    """Run the existing authority's complete verifier on current inputs only."""

    def verify(
        self,
        *,
        bundle: AssuranceBundle,
        authority: ExistingAuthorityAdapter,
        run_id: str,
    ) -> FullVerificationResult:
        started = perf_counter()
        verified = authority.verify_full(bundle)
        if verified.release_eligibility:
            verdict = "VERIFIED"
        elif any(
            value in {"UNKNOWN", "CONFLICTED", "RECHECK_REQUIRED"}
            for value in (
                *verified.action_verdicts.values(),
                *verified.obligation_verdicts.values(),
                *verified.dependency_verdicts.values(),
                verified.escp_status,
                verified.safety_status,
                verified.hitl_status,
                verified.final_gate_status,
            )
        ):
            verdict = "RECHECK_REQUIRED"
        else:
            verdict = "INVALID"
        certificate_validity = {
            f"ACTION:{action_id}": (
                "VALID" if value in {"VERIFIED", "VALID", "PASSED"} else value
            )
            for action_id, value in verified.action_verdicts.items()
        }
        certificate_validity["PLAN"] = (
            "VALID" if verified.release_eligibility else verdict
        )
        body = {
            "run_id": run_id,
            "plan_version_id": bundle.plan_version.plan_version_id,
            "action_verdicts": dict(sorted(verified.action_verdicts.items())),
            "obligation_verdicts": dict(sorted(verified.obligation_verdicts.items())),
            "dependency_verdicts": dict(sorted(verified.dependency_verdicts.items())),
            "certificate_validity": dict(sorted(certificate_validity.items())),
            "escp_status": verified.escp_status,
            "safety_status": verified.safety_status,
            "hitl_status": verified.hitl_status,
            "final_gate_status": verified.final_gate_status,
            "release_eligibility": verified.release_eligibility,
            "verifier_calls": verified.verifier_calls,
            "escp_calls": verified.escp_calls,
            "safety_calls": verified.safety_calls,
            "latency_ms": max(verified.latency_ms, (perf_counter() - started) * 1000.0),
            "full_verdict": verdict,
            "result_hash": "",
            "schema_version": "a-cham-full-verification-result-v1",
        }
        body["result_hash"] = stable_hash(
            {
                key: value
                for key, value in body.items()
                if key not in {"result_hash", "latency_ms"}
            }
        )
        return FullVerificationResult(**body)


__all__ = [
    "ORACLE_NAME",
    "ORACLE_VERSION",
    "FullVerificationOracle",
]
