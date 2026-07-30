"""Compile initial action/plan certificates from deterministic authority outputs."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Callable, Iterable

from ..contracts import (
    ASSURANCE_CERTIFICATE_SCHEMA_VERSION,
    AssuranceCertificate,
    CertificateDependency,
    DependencyCompilationReport,
    NormalizedAssuranceRuntimeResult,
    PlanDependency,
    PlanVersion,
    stable_hash,
    utc_iso,
)
from ..contracts.common import stable_record_hash
from .existing_results import build_certificate_dependencies
from .plan_adapter import IdGenerator, deterministic_id


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _text(value: Any) -> str | None:
    if value is None:
        return None
    result = str(value).strip()
    return result or None


def _confirmation_states(
    normalized: NormalizedAssuranceRuntimeResult,
) -> dict[str, str]:
    result: dict[str, str] = {}
    for item in normalized.hitl_receipts:
        for key, status in (
            ("approved_confirmation_ids", "approved"),
            ("rejected_confirmation_ids", "rejected"),
            ("pending_confirmation_ids", "pending"),
        ):
            for identifier in _list(item.get(key)):
                result[str(identifier)] = status
        identifier = _text(item.get("confirmation_id"))
        if identifier:
            result[identifier] = str(item.get("status") or "pending").lower()
    return result


def _final_gate_released(normalized: NormalizedAssuranceRuntimeResult) -> bool:
    final = normalized.final_gate_result
    status = str(final.get("release_status") or final.get("final_status") or "")
    return bool(
        final.get("action_briefing_released") is True
        and status in {"released", "released_with_disclosures"}
    )


def _final_gate_denied(normalized: NormalizedAssuranceRuntimeResult) -> bool:
    final = normalized.final_gate_result
    status = str(final.get("release_status") or final.get("final_status") or "")
    return bool(final) and (
        status not in {"released", "released_with_disclosures"}
        or final.get("action_briefing_released") is False
    )


def _safety_approved_ids(
    normalized: NormalizedAssuranceRuntimeResult,
) -> tuple[set[str], set[str], set[str]]:
    safety = normalized.safety_verification
    approved = {
        str(item.get("action_id"))
        for item in _list(
            safety.get("safety_approved_actions")
            or safety.get("approved_candidate_actions")
        )
        if isinstance(item, dict) and item.get("action_id")
    }
    conditional = {
        str(item.get("action_id"))
        for item in _list(safety.get("conditionally_approved_actions"))
        if isinstance(item, dict) and item.get("action_id")
    }
    blocked = {
        str(item.get("action_id") or item.get("blocked_action_id"))
        for item in _list(safety.get("blocked_actions"))
        + _list(safety.get("blocked_actions_enforced"))
        if isinstance(item, dict)
        and (item.get("action_id") or item.get("blocked_action_id"))
    }
    return approved, conditional, blocked


def _proof_payload(
    *,
    normalized: NormalizedAssuranceRuntimeResult,
    plan: PlanVersion,
    dependencies: list[PlanDependency],
    report: DependencyCompilationReport,
    verified_action_ids: list[str],
    failed_action_ids: list[str],
    action_certificate_ids: list[str],
    final_gate_reference: dict[str, Any],
    action_scope: str | None = None,
) -> dict[str, Any]:
    scope_deps = [
        item
        for item in dependencies
        if action_scope is None or item.action_id in {action_scope, "PLAN_SCOPE"}
    ]
    failed = [item for item in scope_deps if item.current_status != "VALID"]
    critical_failed = [item for item in failed if item.is_hard]
    return {
        "proof_schema_version": "a-cham-initial-proof-v1",
        "plan_version_id": plan.plan_version_id,
        "snapshot_id": plan.based_on_snapshot_id,
        "verified_action_ids": sorted(verified_action_ids),
        "failed_action_ids": sorted(failed_action_ids),
        "action_certificate_ids": sorted(action_certificate_ids),
        "dependency_ids": sorted(item.dependency_id for item in scope_deps),
        "critical_dependency_ids": sorted(
            item.dependency_id for item in scope_deps if item.is_hard
        ),
        "missing_dependency_ids": sorted(
            item.dependency_id for item in failed if item.current_status == "UNKNOWN"
        ),
        "critical_missing_dependencies": sorted(report.critical_missing_dependencies),
        "mandatory_action_results": {
            action_id: action_id in verified_action_ids
            for action_id in sorted(normalized.mandatory_actions)
        },
        "forbidden_action_results": {
            action_id: action_id not in {step["action_id"] for step in plan.plan_steps}
            for action_id in sorted(normalized.forbidden_actions)
        },
        "blocked_action_results": {
            action_id: action_id not in {step["action_id"] for step in plan.plan_steps}
            for action_id in sorted(normalized.blocked_actions)
        },
        "precondition_results": {
            item.dependency_source_id: item.current_status
            for item in scope_deps
            if item.dependency_type == "PRECONDITION"
        },
        "stale_state_results": {
            item.dependency_source_id: item.invalidation_reason
            for item in scope_deps
            if item.dependency_type == "STATE" and item.invalidation_reason
        },
        "contradiction_results": {
            item.dependency_source_id: item.current_status
            for item in scope_deps
            if item.current_status == "CONFLICTED"
        },
        "hitl_results": {
            key: value
            for key, value in sorted(_confirmation_states(normalized).items())
        },
        "ordering_results": {
            "normalization_errors": sorted(
                item
                for item in normalized.normalization_errors
                if item.startswith(("ordering_", "cyclic_ordering"))
            ),
            "valid": not any(
                item.startswith(("ordering_", "cyclic_ordering"))
                for item in normalized.normalization_errors
            ),
        },
        "verifier_results": {
            "escp": deepcopy(normalized.escp_verification),
            "safety_decision_status": normalized.safety_verification.get(
                "decision_status"
            ),
            "dependency_compilation_status": report.status,
        },
        "final_gate_reference": final_gate_reference,
        "critical_failed_dependency_ids": sorted(
            item.dependency_id for item in critical_failed
        ),
        "provenance": {
            "trace_id": normalized.trace_id,
            "run_id": normalized.run_id,
            "compiler": "compile_initial_assurance_certificates",
        },
    }


def _certificate(
    *,
    normalized: NormalizedAssuranceRuntimeResult,
    plan: PlanVersion,
    report: DependencyCompilationReport,
    dependencies: list[PlanDependency],
    certificate_type: str,
    action_id: str | None,
    plan_step_id: str | None,
    verification_status: str,
    release_eligibility: str,
    failure_reasons: Iterable[str],
    verified_action_ids: list[str],
    failed_action_ids: list[str],
    action_certificate_ids: list[str],
    clock: Callable[[], Any],
    id_generator: IdGenerator,
) -> AssuranceCertificate:
    created = utc_iso(clock())
    final_reference = {
        "schema_version": normalized.final_gate_result.get("schema_version"),
        "release_status": normalized.final_gate_result.get("release_status")
        or normalized.final_gate_result.get("final_status"),
        "action_briefing_released": normalized.final_gate_result.get(
            "action_briefing_released"
        ),
        "release_certificate_id": _text(
            _dict(normalized.final_gate_result.get("release_certificate")).get(
                "certificate_id"
            )
        ),
    }
    proof = _proof_payload(
        normalized=normalized,
        plan=plan,
        dependencies=dependencies,
        report=report,
        verified_action_ids=verified_action_ids,
        failed_action_ids=failed_action_ids,
        action_certificate_ids=action_certificate_ids,
        final_gate_reference=final_reference,
        action_scope=action_id,
    )
    dependency_hash = stable_hash(
        sorted(
            item.dependency_hash()
            for item in dependencies
            if action_id is None or item.action_id in {action_id, "PLAN_SCOPE"}
        )
    )
    body = {
        "certificate_type": certificate_type,
        "plan_id": plan.plan_id,
        "plan_version_id": plan.plan_version_id,
        "action_id": action_id,
        "plan_step_id": plan_step_id,
        "verification_status": verification_status,
        "release_eligibility": release_eligibility,
        "issued_by": "deterministic_safety_assurance_engine",
        "verifier_name": "existing_runtime_authority_chain",
        "verifier_version": normalized.verifier_versions.get("safety", "unknown"),
        "policy_bundle_version": normalized.policy_bundle_version or "unknown",
        "resource_bundle_hash": normalized.source_artifacts.get("action_catalog_hash")
        or "unknown",
        "snapshot_id": plan.based_on_snapshot_id,
        "dependency_hash": dependency_hash,
        "proof_payload": proof,
        "failure_reasons": sorted(
            set(str(item) for item in failure_reasons if str(item))
        ),
        "valid_from": created,
        "valid_until": None,
        "real_world_execution_allowed": False,
        "schema_version": ASSURANCE_CERTIFICATE_SCHEMA_VERSION,
    }
    certificate_id = id_generator("CERT", body)
    payload = {
        "certificate_id": certificate_id,
        **body,
        "revoked_at": None,
        "revocation_reason": None,
        "certificate_hash": "",
        "created_at": created,
        "updated_at": created,
        "source": "initial_assurance_compiler",
        "provenance": {
            "authority": "deterministic_safety_assurance_engine",
            "compiled_by": "compile_initial_assurance_certificates",
            "trace_id": normalized.trace_id,
            "run_id": normalized.run_id,
        },
        "metadata": {},
    }
    payload["certificate_hash"] = stable_record_hash(
        payload,
        exclude=(
            "certificate_hash",
            "verification_status",
            "release_eligibility",
            "created_at",
            "updated_at",
            "revoked_at",
            "revocation_reason",
        ),
    )
    return AssuranceCertificate(**payload)


def compile_initial_assurance_certificates(
    normalized_result: NormalizedAssuranceRuntimeResult,
    plan_version: PlanVersion,
    plan_dependencies: Iterable[PlanDependency],
    compilation_report: DependencyCompilationReport,
    *,
    clock: Callable[[], Any],
    id_generator: IdGenerator | None = None,
) -> tuple[list[AssuranceCertificate], list[CertificateDependency]]:
    """Compile action and plan certificates without changing authority outputs."""
    generator = id_generator or deterministic_id
    dependencies = list(plan_dependencies)
    approved, conditional, blocked = _safety_approved_ids(normalized_result)
    safety_status = str(
        normalized_result.safety_verification.get("decision_status") or ""
    )
    escp_valid = normalized_result.escp_verification.get("plan_valid") is True
    final_denied = _final_gate_denied(normalized_result)
    final_released = _final_gate_released(normalized_result)
    confirmation_states = _confirmation_states(normalized_result)
    required_confirmation_ids = {
        str(item.get("confirmation_id"))
        for item in normalized_result.hitl_requirements
        if item.get("confirmation_id")
    }
    hitl_complete = not required_confirmation_ids or required_confirmation_ids.issubset(
        {
            key
            for key, value in confirmation_states.items()
            if value in {"approved", "confirmed", "completed"}
        }
    )
    certificates: list[AssuranceCertificate] = []
    action_certificate_ids: list[str] = []
    action_statuses: dict[str, str] = {}
    for step in plan_version.plan_steps:
        action_id = str(step["action_id"])
        scoped = [
            item for item in dependencies if item.action_id in {action_id, "PLAN_SCOPE"}
        ]
        failed = [
            item for item in scoped if item.current_status in {"INVALID", "CONFLICTED"}
        ]
        unknown = [item for item in scoped if item.current_status == "UNKNOWN"]
        reasons: list[str] = []
        if not escp_valid:
            reasons.append("escp_plan_not_verified")
        if safety_status in {"blocked", "unavailable_fail_closed", "revision_required"}:
            reasons.append(f"safety_{safety_status}")
        if action_id in blocked or action_id not in approved | conditional:
            reasons.append("action_not_safety_approved")
        if failed:
            reasons.extend(
                f"dependency_{item.current_status.lower()}:{item.dependency_source_id}"
                for item in failed
            )
        if unknown:
            reasons.extend(
                f"dependency_unknown:{item.dependency_source_id}" for item in unknown
            )
        if (
            f"action:{action_id}:explicit_support"
            in compilation_report.critical_missing_dependencies
        ):
            reasons.append("explicit_action_support_missing")
        if action_id in conditional and not hitl_complete:
            reasons.append("required_hitl_not_complete")
        if final_denied:
            reasons.append("final_gate_denied")
        if reasons:
            status = (
                "INVALID"
                if any(
                    item.startswith(
                        (
                            "safety_",
                            "action_not",
                            "dependency_invalid",
                            "dependency_conflicted",
                            "final_gate",
                        )
                    )
                    for item in reasons
                )
                else "INCOMPLETE"
            )
        else:
            status = "VERIFIED"
        action_statuses[action_id] = status
        certificate = _certificate(
            normalized=normalized_result,
            plan=plan_version,
            report=compilation_report,
            dependencies=scoped,
            certificate_type="ACTION",
            action_id=action_id,
            plan_step_id=str(step["step_id"]),
            verification_status=status,
            release_eligibility="ELIGIBLE"
            if status == "VERIFIED" and final_released
            else "NOT_ELIGIBLE",
            failure_reasons=reasons,
            verified_action_ids=[action_id] if status == "VERIFIED" else [],
            failed_action_ids=[action_id] if status != "VERIFIED" else [],
            action_certificate_ids=[],
            clock=clock,
            id_generator=generator,
        )
        certificates.append(certificate)
        action_certificate_ids.append(certificate.certificate_id)
    plan_reasons: list[str] = []
    if not escp_valid:
        plan_reasons.append("escp_plan_not_verified")
    if safety_status in {"blocked", "unavailable_fail_closed", "revision_required"}:
        plan_reasons.append(f"safety_{safety_status}")
    if final_denied:
        plan_reasons.append("final_gate_denied")
    if compilation_report.status in {"INVALID", "INCOMPLETE", "PARTIAL"}:
        plan_reasons.append(
            f"dependency_compilation_{compilation_report.status.lower()}"
        )
    if not hitl_complete:
        plan_reasons.append("required_hitl_not_complete")
    if any(status == "INVALID" for status in action_statuses.values()):
        plan_reasons.append("invalid_action_certificate")
    if any(status == "INCOMPLETE" for status in action_statuses.values()):
        plan_reasons.append("incomplete_action_certificate")
    if plan_reasons:
        plan_status = (
            "INVALID"
            if any(
                item
                in {
                    "escp_plan_not_verified",
                    "final_gate_denied",
                    "invalid_action_certificate",
                }
                or item.startswith("safety_")
                for item in plan_reasons
            )
            else "INCOMPLETE"
        )
    else:
        plan_status = "VERIFIED"
    plan_certificate = _certificate(
        normalized=normalized_result,
        plan=plan_version,
        report=compilation_report,
        dependencies=dependencies,
        certificate_type="PLAN",
        action_id=None,
        plan_step_id=None,
        verification_status=plan_status,
        release_eligibility="ELIGIBLE"
        if plan_status == "VERIFIED" and final_released
        else "NOT_ELIGIBLE",
        failure_reasons=plan_reasons,
        verified_action_ids=[
            key for key, value in action_statuses.items() if value == "VERIFIED"
        ],
        failed_action_ids=[
            key for key, value in action_statuses.items() if value != "VERIFIED"
        ],
        action_certificate_ids=action_certificate_ids,
        clock=clock,
        id_generator=generator,
    )
    certificates.append(plan_certificate)
    links: list[CertificateDependency] = []
    for certificate in certificates:
        scoped = [
            item
            for item in dependencies
            if certificate.certificate_type == "PLAN"
            or item.action_id in {certificate.action_id, "PLAN_SCOPE"}
        ]
        links.extend(
            build_certificate_dependencies(
                certificate,
                scoped,
                created_at=certificate.created_at,
                source="initial_assurance_compiler",
                provenance={
                    "trace_id": normalized_result.trace_id,
                    "run_id": normalized_result.run_id,
                },
            )
        )
    return certificates, links


__all__ = ["compile_initial_assurance_certificates"]
