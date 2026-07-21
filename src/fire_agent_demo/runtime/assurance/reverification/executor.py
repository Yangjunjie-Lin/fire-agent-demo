"""Selective executor that preserves the existing authority order."""

from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter
from typing import Sequence

from ..contracts.common import stable_hash
from .authority import ExistingAuthorityAdapter
from .cache import VerificationCache, build_verification_cache_key
from .contracts import (
    AssuranceBundle,
    CacheLookupResult,
    CertificateReuseDecision,
    IncrementalVerificationResult,
    ReverificationScope,
)
from .enums import ReuseDecision


EXECUTOR_NAME = "a_cham_selective_reverification_executor"
EXECUTOR_VERSION = "1.0.0"

_PASSING = frozenset(
    {
        "VERIFIED",
        "VALID",
        "PASSED",
        "approved",
        "approved_with_confirmation",
        "human_confirmed",
        "human_confirmation_not_required",
        "released",
        "released_with_disclosures",
    }
)
_UNCERTAIN = frozenset({"UNKNOWN", "CONFLICTED", "RECHECK_REQUIRED"})


def _normalize_verdict(value: str) -> str:
    if value in _PASSING:
        return "VERIFIED"
    if value in _UNCERTAIN:
        return value
    return "INVALID"


@dataclass(frozen=True, slots=True)
class SelectiveExecution:
    result: IncrementalVerificationResult
    cache_lookups: tuple[CacheLookupResult, ...]


def _result(payload: dict) -> IncrementalVerificationResult:
    payload["result_hash"] = ""
    payload["result_hash"] = stable_hash(
        {
            key: value
            for key, value in payload.items()
            if key not in {"result_hash", "latency_ms"}
        }
    )
    return IncrementalVerificationResult(**payload)


class SelectiveReverificationExecutor:
    """Reuse proof results, re-run affected authority checks, then Final Gate."""

    def execute(
        self,
        *,
        old_bundle: AssuranceBundle,
        new_bundle: AssuranceBundle,
        semantic_diff_id: str,
        scope: ReverificationScope,
        reuse_decisions: Sequence[CertificateReuseDecision],
        cache: VerificationCache,
        authority: ExistingAuthorityAdapter,
        run_id: str,
    ) -> SelectiveExecution:
        started = perf_counter()
        if scope.old_plan_version_id != old_bundle.plan_version.plan_version_id:
            raise ValueError("scope old PlanVersion mismatch")
        if scope.new_plan_version_id != new_bundle.plan_version.plan_version_id:
            raise ValueError("scope new PlanVersion mismatch")
        if scope.full_fallback_required:
            full = authority.verify_full(new_bundle)
            verdict = (
                "VERIFIED"
                if full.release_eligibility
                and all(
                    _normalize_verdict(item) == "VERIFIED"
                    for item in full.action_verdicts.values()
                )
                else "RECHECK_REQUIRED"
                if any(item in _UNCERTAIN for item in full.action_verdicts.values())
                else "INVALID"
            )
            payload = {
                "run_id": run_id,
                "old_plan_version_id": old_bundle.plan_version.plan_version_id,
                "new_plan_version_id": new_bundle.plan_version.plan_version_id,
                "semantic_diff_id": semantic_diff_id,
                "scope_id": scope.scope_id,
                "preserved_certificate_ids": (),
                "reused_source_certificate_ids": (),
                "new_certificate_ids": (),
                "rejected_reuse_decision_ids": tuple(
                    sorted(item.decision_id for item in reuse_decisions)
                ),
                "cache_hits": 0,
                "cache_misses": 0,
                "cache_rejections": 0,
                "reverified_dependency_ids": tuple(
                    sorted(item.dependency_id for item in new_bundle.dependencies)
                ),
                "reverified_action_ids": tuple(sorted(full.action_verdicts)),
                "reverified_step_ids": tuple(
                    sorted(
                        str(item["step_id"])
                        for item in new_bundle.plan_version.plan_steps
                    )
                ),
                "full_reverified_components": (
                    "ESCP",
                    "SAFETY",
                    "HITL",
                    "FINAL_GATE",
                ),
                "action_verdicts": dict(sorted(full.action_verdicts.items())),
                "obligation_verdicts": dict(sorted(full.obligation_verdicts.items())),
                "dependency_verdicts": dict(sorted(full.dependency_verdicts.items())),
                "certificate_validity": {
                    **{
                        f"ACTION:{action_id}": (
                            "VALID"
                            if _normalize_verdict(value) == "VERIFIED"
                            else _normalize_verdict(value)
                        )
                        for action_id, value in sorted(full.action_verdicts.items())
                    },
                    "PLAN": "VALID" if full.release_eligibility else verdict,
                },
                "escp_status": full.escp_status,
                "safety_status": full.safety_status,
                "hitl_status": full.hitl_status,
                "final_gate_status": full.final_gate_status,
                "release_eligibility": full.release_eligibility,
                "dependency_completeness_assumption_satisfied": new_bundle.dependency_completeness_assumption_satisfied,
                "full_fallback_used": True,
                "verification_scope_ratio": 1.0,
                "certificate_reuse_ratio": 0.0,
                "verifier_calls": full.verifier_calls,
                "escp_calls": full.escp_calls,
                "safety_calls": full.safety_calls,
                "latency_ms": (perf_counter() - started) * 1000.0,
                "incremental_verdict": verdict,
                "result_hash": "",
                "warnings": tuple(sorted(scope.reason_codes)),
                "errors": (),
                "schema_version": "a-cham-incremental-verification-result-v1",
            }
            return SelectiveExecution(result=_result(payload), cache_lookups=())

        old_certificate_map = {
            item.certificate_id: item for item in old_bundle.certificates
        }
        decision_by_action = {
            item.target_action_id: item
            for item in reuse_decisions
            if item.target_action_id is not None
        }
        action_verdicts: dict[str, str] = {}
        reused_source_ids: set[str] = set()
        lookups: list[CacheLookupResult] = []
        additional_reverify = set(scope.reverify_action_ids)
        for action_id in scope.reuse_eligible_action_ids:
            decision = decision_by_action.get(action_id)
            if decision is None or decision.decision is not ReuseDecision.REUSE_ALLOWED:
                additional_reverify.add(action_id)
                continue
            source = old_certificate_map.get(decision.source_certificate_id)
            if source is None:
                additional_reverify.add(action_id)
                continue
            key = build_verification_cache_key(
                new_bundle,
                action_id=action_id,
                verifier_name=source.verifier_name,
                verifier_version=source.verifier_version,
            )
            lookup, entry = cache.lookup(
                key=key,
                source_certificate=source,
                reuse_decision=decision,
            )
            lookups.append(lookup)
            if entry is not None:
                cached = str(
                    entry.verification_result.get("verdict")
                    or entry.verification_result.get("status")
                    or "UNKNOWN"
                )
                action_verdicts[action_id] = _normalize_verdict(cached)
            else:
                action_verdicts[action_id] = _normalize_verdict(
                    old_bundle.action_verdicts.get(
                        action_id, source.verification_status
                    )
                )
            if action_verdicts[action_id] == "VERIFIED":
                reused_source_ids.add(source.certificate_id)
            else:
                additional_reverify.add(action_id)
                action_verdicts.pop(action_id, None)

        reverify_action_ids = tuple(sorted(additional_reverify))
        if reverify_action_ids:
            verified = authority.verify_actions(new_bundle, reverify_action_ids)
            for action_id in reverify_action_ids:
                action_verdicts[action_id] = _normalize_verdict(
                    str(verified.get(action_id, "UNKNOWN"))
                )
        all_action_ids = {
            str(item["action_id"]) for item in new_bundle.plan_version.plan_steps
        }
        for action_id in all_action_ids:
            action_verdicts.setdefault(action_id, "RECHECK_REQUIRED")

        obligation_verdicts = {
            item: _normalize_verdict(
                str(
                    old_bundle.obligation_verdicts.get(
                        item,
                        new_bundle.obligation_verdicts.get(item, "UNKNOWN"),
                    )
                )
            )
            for item in scope.reuse_eligible_obligation_ids
        }
        if scope.reverify_obligation_ids:
            verified_obligations = authority.verify_obligations(
                new_bundle, scope.reverify_obligation_ids
            )
            for obligation_id in scope.reverify_obligation_ids:
                obligation_verdicts[obligation_id] = _normalize_verdict(
                    str(verified_obligations.get(obligation_id, "UNKNOWN"))
                )
        dependency_verdicts = {
            item.dependency_id: item.current_status for item in new_bundle.dependencies
        }
        escp_status = (
            authority.verify_escp(new_bundle, reverify_action_ids)
            if scope.reverify_escp
            else old_bundle.escp_status
        )
        safety_status = (
            authority.verify_safety(new_bundle, action_verdicts)
            if scope.reverify_safety
            else old_bundle.safety_status
        )
        hitl_status = (
            authority.verify_hitl(new_bundle)
            if scope.reverify_hitl
            else old_bundle.hitl_status
        )
        if scope.reverify_final_gate:
            final_gate_status, release = authority.verify_final_gate(
                new_bundle,
                action_verdicts,
                obligation_verdicts,
                safety_status,
                hitl_status,
            )
        else:
            final_gate_status = old_bundle.final_gate_status
            release = old_bundle.release_eligibility
        all_verified = all(
            value == "VERIFIED"
            for value in (*action_verdicts.values(), *obligation_verdicts.values())
        ) and all(value == "VALID" for value in dependency_verdicts.values())
        stages_pass = all(
            value in _PASSING
            for value in (escp_status, safety_status, hitl_status, final_gate_status)
        )
        release = bool(
            release
            and all_verified
            and stages_pass
            and new_bundle.dependency_completeness_assumption_satisfied
        )
        if release:
            verdict = "VERIFIED"
        elif any(
            value in _UNCERTAIN
            for value in (
                *action_verdicts.values(),
                *obligation_verdicts.values(),
                *dependency_verdicts.values(),
                escp_status,
                safety_status,
                hitl_status,
                final_gate_status,
            )
        ):
            verdict = "RECHECK_REQUIRED"
        else:
            verdict = "INVALID"
        preserved = tuple(sorted(scope.preserve_certificate_ids))
        certificate_validity = {
            f"ACTION:{action_id}": ("VALID" if verdict == "VERIFIED" else verdict)
            for action_id, verdict in action_verdicts.items()
        }
        certificate_validity["PLAN"] = "VALID" if release else verdict
        total_actions = max(1, len(all_action_ids))
        scope_ratio = len(reverify_action_ids) / total_actions
        reusable_certificates = len(preserved) + len(reused_source_ids)
        certificate_ratio = reusable_certificates / max(1, len(old_bundle.certificates))
        payload = {
            "run_id": run_id,
            "old_plan_version_id": old_bundle.plan_version.plan_version_id,
            "new_plan_version_id": new_bundle.plan_version.plan_version_id,
            "semantic_diff_id": semantic_diff_id,
            "scope_id": scope.scope_id,
            "preserved_certificate_ids": preserved,
            "reused_source_certificate_ids": tuple(sorted(reused_source_ids)),
            "new_certificate_ids": (),
            "rejected_reuse_decision_ids": tuple(
                sorted(
                    item.decision_id
                    for item in reuse_decisions
                    if item.decision is not ReuseDecision.REUSE_ALLOWED
                )
            ),
            "cache_hits": sum(item.accepted_cache_hit for item in lookups),
            "cache_misses": sum(item.cache_miss for item in lookups),
            "cache_rejections": sum(item.rejected_cache_hit for item in lookups),
            "reverified_dependency_ids": tuple(
                sorted(
                    item.dependency_id
                    for item in new_bundle.dependencies
                    if item.action_id in reverify_action_ids
                    or item.action_id == "PLAN_SCOPE"
                    and scope.reverify_obligation_ids
                )
            ),
            "reverified_action_ids": reverify_action_ids,
            "reverified_step_ids": tuple(sorted(scope.reverify_step_ids)),
            "full_reverified_components": (),
            "action_verdicts": dict(sorted(action_verdicts.items())),
            "obligation_verdicts": dict(sorted(obligation_verdicts.items())),
            "dependency_verdicts": dict(sorted(dependency_verdicts.items())),
            "certificate_validity": dict(sorted(certificate_validity.items())),
            "escp_status": escp_status,
            "safety_status": safety_status,
            "hitl_status": hitl_status,
            "final_gate_status": final_gate_status,
            "release_eligibility": release,
            "dependency_completeness_assumption_satisfied": new_bundle.dependency_completeness_assumption_satisfied,
            "full_fallback_used": False,
            "verification_scope_ratio": scope_ratio,
            "certificate_reuse_ratio": min(1.0, certificate_ratio),
            "verifier_calls": len(reverify_action_ids)
            + len(scope.reverify_obligation_ids),
            "escp_calls": int(scope.reverify_escp),
            "safety_calls": int(scope.reverify_safety),
            "latency_ms": (perf_counter() - started) * 1000.0,
            "incremental_verdict": verdict,
            "result_hash": "",
            "warnings": (),
            "errors": (),
            "schema_version": "a-cham-incremental-verification-result-v1",
        }
        return SelectiveExecution(result=_result(payload), cache_lookups=tuple(lookups))


__all__ = [
    "EXECUTOR_NAME",
    "EXECUTOR_VERSION",
    "SelectiveExecution",
    "SelectiveReverificationExecutor",
]
