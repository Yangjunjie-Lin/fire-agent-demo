"""Fail-closed 22-condition certificate and proof-fragment reuse policy."""

from __future__ import annotations

from typing import Any, Callable, Sequence

from ..contracts import AssuranceCertificate, PlanDependency
from ..contracts.common import parse_utc_iso, stable_hash, utc_iso
from .contracts import (
    AssuranceBundle,
    AssuranceSemanticDiff,
    CertificateReuseDecision,
    ReuseConditionCheck,
)
from .enums import ReuseDecision, ReuseType
from .fingerprints import (
    action_dependency_closure_fingerprint,
    action_instance_projection,
    dependency_fingerprint,
    ordering_context_projection,
    verification_context_fingerprint,
)


REUSE_POLICY_NAME = "a_cham_strict_certificate_reuse"
REUSE_POLICY_VERSION = "1.0.0"


def _dependencies(
    bundle: AssuranceBundle, action_id: str | None
) -> list[PlanDependency]:
    if action_id is None:
        return list(bundle.dependencies)
    return [item for item in bundle.dependencies if item.action_id == action_id]


def _structural_dependency_projection(item: PlanDependency) -> dict[str, Any]:
    return {
        "action_id": item.action_id,
        "type": item.dependency_type,
        "source_id": item.dependency_source_id,
        "relation": item.relation_type,
        "operator": item.logical_operator,
        "group": item.metadata.get("logical_group_semantics") or item.logical_group_id,
        "hard": item.is_hard,
        "criticality": item.criticality,
        "authority": item.authority_level,
        "state_field": item.metadata.get("state_field"),
    }


def _valid_at(value: str | None, at_time: str) -> bool:
    return value is None or parse_utc_iso(at_time) < parse_utc_iso(value)


def _snapshot_compatible(old: AssuranceBundle, new: AssuranceBundle) -> bool:
    if old.snapshot_id == new.snapshot_id:
        return True
    proof = new.snapshot_compatibility
    return bool(
        proof.get("compatible") is True
        and proof.get("source_snapshot_id") == old.snapshot_id
        and proof.get("target_snapshot_id") == new.snapshot_id
        and proof.get("proof_hash")
        and proof.get("authority") in {"STATE_SOURCE", "SYSTEM_DERIVED"}
    )


def _hitl_compatible(
    old: AssuranceBundle,
    new: AssuranceBundle,
    *,
    action_id: str | None,
    at_time: str,
) -> bool:
    required = any(
        item.dependency_type == "CONFIRMATION" for item in _dependencies(new, action_id)
    )
    if not required:
        return True
    if old.plan_version.plan_version_id == new.plan_version.plan_version_id:
        return old.confirmation_context == new.confirmation_context
    context = new.confirmation_context
    return bool(
        context.get("allow_cross_plan") is True
        and context.get("source_plan_version_id") == old.plan_version.plan_version_id
        and context.get("target_plan_version_id") == new.plan_version.plan_version_id
        and context.get("status") in {"VALID", "CONFIRMED"}
        and _valid_at(context.get("valid_until"), at_time)
        and context.get("authority") == "HITL_AUTHORITY"
    )


class StrictCertificateReusePolicy:
    """Evaluate every frozen condition; an unproved condition is a failure."""

    def __init__(
        self,
        *,
        clock: Callable[[], Any] = lambda: "1970-01-01T00:00:00+00:00",
    ) -> None:
        self.clock = clock

    def evaluate(
        self,
        *,
        source_certificate: AssuranceCertificate,
        old_bundle: AssuranceBundle,
        new_bundle: AssuranceBundle,
        semantic_diff: AssuranceSemanticDiff,
        invalidation_result: Any | None = None,
    ) -> CertificateReuseDecision:
        created_at = utc_iso(self.clock())
        action_id = source_certificate.action_id
        old_actions = {
            str(item["action_id"]) for item in old_bundle.plan_version.plan_steps
        }
        new_actions = {
            str(item["action_id"]) for item in new_bundle.plan_version.plan_steps
        }
        source_dependencies = _dependencies(old_bundle, action_id)
        target_dependencies = _dependencies(new_bundle, action_id)
        source_closure_hash = action_dependency_closure_fingerprint(
            old_bundle, action_id or "PLAN_SCOPE"
        )
        target_closure_hash = action_dependency_closure_fingerprint(
            new_bundle, action_id or "PLAN_SCOPE"
        )
        source_context_hash = verification_context_fingerprint(
            old_bundle,
            action_id=action_id,
            dependency_closure_hash=source_closure_hash,
        )
        target_context_hash = verification_context_fingerprint(
            new_bundle,
            action_id=action_id,
            dependency_closure_hash=target_closure_hash,
        )
        invalidated = set(semantic_diff.invalidated_certificate_ids)
        if invalidation_result is not None:
            invalidated.update(
                getattr(invalidation_result, "revoked_certificate_ids", ())
            )
            invalidated.update(
                getattr(invalidation_result, "recheck_required_certificate_ids", ())
            )
        old_action_projection = (
            action_instance_projection(
                old_bundle.plan_version,
                action_id,
                old_bundle.dependencies,
                action_catalog_version=old_bundle.action_catalog_version,
            )
            if action_id
            else {"plan_hash": old_bundle.plan_version.plan_hash}
        )
        new_action_projection = (
            action_instance_projection(
                new_bundle.plan_version,
                action_id,
                new_bundle.dependencies,
                action_catalog_version=new_bundle.action_catalog_version,
            )
            if action_id
            else {"plan_hash": new_bundle.plan_version.plan_hash}
        )
        old_order = (
            ordering_context_projection(old_bundle.plan_version, action_id)
            if action_id
            else [
                ordering_context_projection(
                    old_bundle.plan_version, str(item["action_id"])
                )
                for item in old_bundle.plan_version.plan_steps
            ]
        )
        new_order = (
            ordering_context_projection(new_bundle.plan_version, action_id)
            if action_id
            else [
                ordering_context_projection(
                    new_bundle.plan_version, str(item["action_id"])
                )
                for item in new_bundle.plan_version.plan_steps
            ]
        )
        old_predecessors = (
            old_order
            if isinstance(old_order, list)
            else old_order.get("predecessor_action_ids")
        )
        new_predecessors = (
            new_order
            if isinstance(new_order, list)
            else new_order.get("predecessor_action_ids")
        )
        old_successors = (
            old_order
            if isinstance(old_order, list)
            else old_order.get("successor_action_ids")
        )
        new_successors = (
            new_order
            if isinstance(new_order, list)
            else new_order.get("successor_action_ids")
        )
        source_structural = sorted(
            stable_hash(_structural_dependency_projection(item))
            for item in source_dependencies
        )
        target_structural = sorted(
            stable_hash(_structural_dependency_projection(item))
            for item in target_dependencies
        )
        source_versions = sorted(
            (item.dependency_source_id, item.source_version)
            for item in source_dependencies
        )
        target_versions = sorted(
            (item.dependency_source_id, item.source_version)
            for item in target_dependencies
        )
        target_valid = all(
            item.current_status == "VALID"
            and item.validation_status == "VALIDATED"
            and item.review_status != "REJECTED"
            for item in target_dependencies
        )
        target_temporal = all(
            _valid_at(item.valid_until, created_at) for item in target_dependencies
        ) and _valid_at(source_certificate.valid_until, created_at)
        unresolved = any(
            item.current_status in {"UNKNOWN", "CONFLICTED"}
            for item in target_dependencies
        )
        same_plan = (
            old_bundle.plan_version.plan_version_id
            == new_bundle.plan_version.plan_version_id
        )
        checks: Sequence[tuple[str, bool, str]] = (
            (
                "01_CANONICAL_ACTION_IDENTITY",
                action_id is None
                and same_plan
                or action_id in old_actions & new_actions
                and old_action_projection == new_action_projection,
                "ACTION_SEMANTIC_IDENTITY_CHANGED",
            ),
            (
                "02_ACTION_PARAMETERS",
                old_action_projection.get("action_parameters")
                == new_action_projection.get("action_parameters"),
                "ACTION_PARAMETERS_CHANGED",
            ),
            (
                "03_PLAN_STEP_ORDERING",
                old_order == new_order,
                "ACTION_ORDERING_CHANGED",
            ),
            (
                "04_PREDECESSOR_SEMANTICS",
                old_predecessors == new_predecessors,
                "PREDECESSOR_CHANGED",
            ),
            (
                "05_SUCCESSOR_ASSUMPTIONS",
                old_successors == new_successors,
                "SUCCESSOR_ASSUMPTIONS_CHANGED",
            ),
            (
                "06_DIRECT_DEPENDENCIES",
                source_structural == target_structural,
                "DIRECT_DEPENDENCIES_CHANGED",
            ),
            (
                "07_TRANSITIVE_SAFETY_DEPENDENCIES",
                source_closure_hash == target_closure_hash,
                "TRANSITIVE_DEPENDENCY_CLOSURE_CHANGED",
            ),
            ("08_DEPENDENCY_STATUS_VALID", target_valid, "DEPENDENCY_STATUS_NOT_VALID"),
            (
                "09_DEPENDENCY_SOURCE_VERSION",
                source_versions == target_versions,
                "DEPENDENCY_SOURCE_VERSION_CHANGED",
            ),
            (
                "10_SNAPSHOT_COMPATIBILITY",
                _snapshot_compatible(old_bundle, new_bundle),
                "SNAPSHOT_INCOMPATIBLE",
            ),
            ("11_TEMPORAL_VALIDITY", target_temporal, "TEMPORAL_VALIDITY_FAILED"),
            (
                "12_HITL_SCOPE_VALIDITY",
                _hitl_compatible(
                    old_bundle, new_bundle, action_id=action_id, at_time=created_at
                ),
                "HITL_SCOPE_INCOMPATIBLE",
            ),
            (
                "13_POLICY_BUNDLE_VERSION",
                old_bundle.policy_bundle_version == new_bundle.policy_bundle_version,
                "POLICY_BUNDLE_CHANGED",
            ),
            (
                "14_RESOURCE_BUNDLE_HASH",
                old_bundle.resource_bundle_hash == new_bundle.resource_bundle_hash,
                "RESOURCE_BUNDLE_CHANGED",
            ),
            (
                "15_VERIFIER_NAME_VERSION",
                old_bundle.verifier_versions == new_bundle.verifier_versions
                and source_certificate.verifier_version
                in set(new_bundle.verifier_versions.values()),
                "VERIFIER_VERSION_CHANGED",
            ),
            (
                "16_ACTION_CATALOG_VERSION",
                old_bundle.action_catalog_version == new_bundle.action_catalog_version,
                "ACTION_CATALOG_CHANGED",
            ),
            (
                "17_NO_PROMPT6_INVALIDATION",
                source_certificate.certificate_id not in invalidated,
                "SOURCE_CERTIFICATE_INVALIDATED",
            ),
            (
                "18_NO_UNRESOLVED_CONFLICT",
                not unresolved,
                "UNRESOLVED_CRITICAL_DEPENDENCY",
            ),
            (
                "19_DEPENDENCY_COMPLETENESS",
                old_bundle.dependency_completeness_assumption_satisfied
                and new_bundle.dependency_completeness_assumption_satisfied
                and semantic_diff.diff_complete,
                "DEPENDENCY_COMPLETENESS_FALSE",
            ),
            (
                "20_SOURCE_NOT_REVOKED",
                source_certificate.verification_status != "REVOKED"
                and source_certificate.revoked_at is None,
                "SOURCE_CERTIFICATE_REVOKED",
            ),
            (
                "21_SOURCE_COMPLETE_DETERMINISTIC_RESULT",
                source_certificate.verification_status == "VERIFIED"
                and bool(source_certificate.proof_payload)
                and source_certificate.issued_by.lower()
                not in {"agent_brain", "llm", "model"},
                "SOURCE_CERTIFICATE_INCOMPLETE",
            ),
            (
                "22_RELEASE_CONTEXT_UNCHANGED",
                old_bundle.obligation_verdicts == new_bundle.obligation_verdicts
                and old_bundle.policy_bundle_version == new_bundle.policy_bundle_version
                and old_bundle.resource_bundle_hash == new_bundle.resource_bundle_hash,
                "FINAL_GATE_CONTEXT_CHANGED",
            ),
        )
        condition_records = tuple(
            ReuseConditionCheck(
                condition_id=condition,
                passed=bool(passed),
                reason_code="PASSED" if passed else reason,
            )
            for condition, passed, reason in checks
        )
        failed = tuple(
            item.condition_id for item in condition_records if not item.passed
        )
        reason_codes = tuple(
            sorted({item.reason_code for item in condition_records if not item.passed})
        )
        hard_rejections = {
            "SOURCE_CERTIFICATE_REVOKED",
            "SOURCE_CERTIFICATE_INCOMPLETE",
            "UNRESOLVED_CRITICAL_DEPENDENCY",
            "SOURCE_CERTIFICATE_INVALIDATED",
        }
        invalid_input = source_certificate.certificate_id not in {
            item.certificate_id for item in old_bundle.certificates
        } or (action_id is not None and action_id not in new_actions)
        if invalid_input:
            decision = ReuseDecision.INVALID_INPUT
            reuse_type = ReuseType.NO_REUSE
            reason_codes = tuple(sorted({*reason_codes, "INVALID_REUSE_INPUT"}))
        elif not failed:
            decision = ReuseDecision.REUSE_ALLOWED
            reuse_type = (
                ReuseType.PRESERVE_EXISTING_CERTIFICATE
                if same_plan
                else ReuseType.REUSE_PROOF_FRAGMENT
            )
        elif hard_rejections & set(reason_codes):
            decision = ReuseDecision.REUSE_REJECTED
            reuse_type = ReuseType.NO_REUSE
        else:
            decision = ReuseDecision.REVERIFY_REQUIRED
            reuse_type = ReuseType.NO_REUSE
        source_dependency_hash = stable_hash(
            sorted(dependency_fingerprint(item) for item in source_dependencies)
        )
        target_dependency_hash = stable_hash(
            sorted(dependency_fingerprint(item) for item in target_dependencies)
        )
        core = {
            "source_certificate_id": source_certificate.certificate_id,
            "source_plan_version_id": source_certificate.plan_version_id,
            "target_plan_version_id": new_bundle.plan_version.plan_version_id,
            "target_action_id": action_id,
            "decision": decision.value,
            "reuse_type": reuse_type.value,
            "source_dependency_hash": source_dependency_hash,
            "target_dependency_hash": target_dependency_hash,
            "source_context_hash": source_context_hash,
            "target_context_hash": target_context_hash,
            "checked_conditions": tuple(item.to_dict() for item in condition_records),
            "failed_conditions": failed,
            "reason_codes": reason_codes,
            "created_at": created_at,
            "schema_version": "a-cham-certificate-reuse-decision-v1",
        }
        decision_id = f"REUSE_{stable_hash(core)[:24].upper()}"
        payload = {"decision_id": decision_id, **core, "decision_hash": ""}
        payload["decision_hash"] = stable_hash(
            {key: value for key, value in payload.items() if key != "decision_hash"}
        )
        payload["checked_conditions"] = condition_records
        return CertificateReuseDecision(**payload)

    def evaluate_all(
        self,
        *,
        source_certificates: Sequence[AssuranceCertificate],
        old_bundle: AssuranceBundle,
        new_bundle: AssuranceBundle,
        semantic_diff: AssuranceSemanticDiff,
        invalidation_result: Any | None = None,
    ) -> tuple[CertificateReuseDecision, ...]:
        return tuple(
            self.evaluate(
                source_certificate=item,
                old_bundle=old_bundle,
                new_bundle=new_bundle,
                semantic_diff=semantic_diff,
                invalidation_result=invalidation_result,
            )
            for item in sorted(
                source_certificates, key=lambda value: value.certificate_id
            )
        )


__all__ = [
    "REUSE_POLICY_NAME",
    "REUSE_POLICY_VERSION",
    "StrictCertificateReusePolicy",
]
