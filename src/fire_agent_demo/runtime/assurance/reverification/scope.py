"""Conservative classification of selective and full re-verification scope."""

from __future__ import annotations

from typing import Any

from ..contracts.common import stable_hash
from .contracts import (
    AssuranceBundle,
    AssuranceSemanticDiff,
    ReverificationScope,
    VerificationDependencyClosure,
)


_FULL_FALLBACK_CONTEXTS = frozenset(
    {"POLICY_BUNDLE", "RESOURCE_BUNDLE", "VERIFIER_VERSIONS", "ACTION_CATALOG"}
)


class ReverificationScopeClassifier:
    """Produce disjoint reuse/reverify/full classes and stage obligations."""

    def classify(
        self,
        *,
        old_bundle: AssuranceBundle,
        new_bundle: AssuranceBundle,
        semantic_diff: AssuranceSemanticDiff,
        closure: VerificationDependencyClosure,
        invalidation_result: Any | None = None,
        historical_equivalence_mismatch: bool = False,
        cache_integrity_failure: bool = False,
    ) -> ReverificationScope:
        all_actions = {
            str(step["action_id"]) for step in new_bundle.plan_version.plan_steps
        }
        step_action = {
            str(step["step_id"]): str(step["action_id"])
            for step in new_bundle.plan_version.plan_steps
        }
        directly_changed_steps = {
            new_id for _, new_id in semantic_diff.modified_step_pairs
        } | {new_id for _, new_id in semantic_diff.reordered_step_pairs}
        reverify_actions = set(closure.affected_action_ids)
        reverify_actions.update(
            step_action[item] for item in directly_changed_steps if item in step_action
        )
        reverify_actions.update(
            step_action[item]
            for item in semantic_diff.added_step_ids
            if item in step_action
        )
        reverify_actions &= all_actions
        reverify_steps = set(closure.affected_plan_step_ids) | directly_changed_steps
        reverify_steps.update(semantic_diff.added_step_ids)
        reverify_steps &= set(step_action)

        reasons = set(closure.reason_codes)
        fallback = False
        if not semantic_diff.diff_complete:
            fallback = True
            reasons.add("SEMANTIC_DIFF_INCOMPLETE")
        if not closure.closure_complete:
            fallback = True
            reasons.add("DEPENDENCY_CLOSURE_INCOMPLETE")
        if not new_bundle.dependency_completeness_assumption_satisfied:
            fallback = True
            reasons.add("DEPENDENCY_COMPLETENESS_FALSE")
        if _FULL_FALLBACK_CONTEXTS & set(semantic_diff.context_changes):
            fallback = True
            reasons.add("GLOBAL_VERIFICATION_CONTEXT_CHANGED")
        validation = new_bundle.graph.validate(at_time=new_bundle.created_at)
        if validation.errors:
            fallback = True
            reasons.add("GRAPH_VALIDATION_FAILED")
        if historical_equivalence_mismatch:
            fallback = True
            reasons.add("HISTORICAL_INCREMENTAL_FULL_MISMATCH")
        if cache_integrity_failure:
            fallback = True
            reasons.add("CACHE_INTEGRITY_FAILURE")
        if (
            new_bundle.plan_version.parent_plan_version_id
            not in {
                None,
                old_bundle.plan_version.plan_version_id,
            }
            and new_bundle.plan_version.plan_version_id
            != old_bundle.plan_version.plan_version_id
        ):
            fallback = True
            reasons.add("PLAN_LINEAGE_INVALID")
        if fallback:
            full_actions = set(all_actions)
            reverify_actions.clear()
            reuse_actions: set[str] = set()
            reverify_steps = set(step_action)
        else:
            full_actions = set()
            reuse_actions = all_actions - reverify_actions

        same_plan = (
            old_bundle.plan_version.plan_version_id
            == new_bundle.plan_version.plan_version_id
        )
        invalidated_ids = set(semantic_diff.invalidated_certificate_ids)
        prompt6_preservable = (
            set(getattr(invalidation_result, "preservable_certificate_ids", ()))
            if invalidation_result is not None
            else {item.certificate_id for item in old_bundle.certificates}
        )
        preserve_certificate_ids = {
            item
            for item in semantic_diff.unchanged_certificate_candidates
            if same_plan and item in prompt6_preservable and item not in invalidated_ids
        }
        reuse_proof_ids: set[str] = set()
        if not same_plan and not fallback:
            reuse_proof_ids = {
                certificate.certificate_id
                for certificate in old_bundle.certificates
                if certificate.certificate_type == "ACTION"
                and certificate.action_id in reuse_actions
                and certificate.verification_status == "VERIFIED"
                and certificate.revoked_at is None
                and certificate.certificate_id not in invalidated_ids
            }
        reject_certificate_ids = {
            certificate.certificate_id
            for certificate in old_bundle.certificates
            if certificate.certificate_id not in preserve_certificate_ids
            and certificate.certificate_id not in reuse_proof_ids
        }
        changed_plan = not same_plan
        changed_actions_or_order = bool(
            semantic_diff.modified_step_pairs
            or semantic_diff.reordered_step_pairs
            or semantic_diff.added_step_ids
            or semantic_diff.removed_step_ids
            or reverify_actions
            or full_actions
        )
        reverify_escp = bool(changed_plan or changed_actions_or_order or fallback)
        reverify_safety = bool(changed_plan or changed_actions_or_order or fallback)
        reverify_hitl = bool(
            changed_plan
            or semantic_diff.changed_confirmations
            or "HITL_CONTEXT" in semantic_diff.context_changes
            or fallback
        )
        reverify_final_gate = bool(
            changed_plan
            or reverify_safety
            or reverify_hitl
            or semantic_diff.changed_obligations
            or semantic_diff.changed_resources
            or fallback
        )
        all_obligations = set(new_bundle.obligation_verdicts)
        reverify_obligations = set(closure.affected_obligation_ids) | set(
            semantic_diff.changed_obligations
        )
        if fallback:
            reverify_obligations = all_obligations
        reuse_obligations = all_obligations - reverify_obligations
        scope_complete = bool(not fallback and closure.closure_complete)
        core = {
            "old_plan_version_id": old_bundle.plan_version.plan_version_id,
            "new_plan_version_id": new_bundle.plan_version.plan_version_id,
            "reuse_eligible_action_ids": tuple(sorted(reuse_actions)),
            "reverify_action_ids": tuple(sorted(reverify_actions)),
            "full_reverify_action_ids": tuple(sorted(full_actions)),
            "reuse_eligible_step_ids": tuple(sorted(set(step_action) - reverify_steps)),
            "reverify_step_ids": tuple(sorted(reverify_steps)),
            "reuse_eligible_obligation_ids": tuple(sorted(reuse_obligations)),
            "reverify_obligation_ids": tuple(sorted(reverify_obligations)),
            "preserve_certificate_ids": tuple(sorted(preserve_certificate_ids)),
            "reuse_proof_from_certificate_ids": tuple(sorted(reuse_proof_ids)),
            "revoke_or_reject_certificate_ids": tuple(sorted(reject_certificate_ids)),
            "reverify_escp": reverify_escp,
            "reverify_safety": reverify_safety,
            "reverify_hitl": reverify_hitl,
            "reverify_final_gate": reverify_final_gate,
            "dependency_completeness_assumption_satisfied": new_bundle.dependency_completeness_assumption_satisfied,
            "scope_complete": scope_complete,
            "full_fallback_required": fallback,
            "reason_codes": tuple(sorted(reasons)),
            "schema_version": "a-cham-reverification-scope-v1",
        }
        scope_id = f"REVSCOPE_{stable_hash(core)[:24].upper()}"
        payload = {"scope_id": scope_id, **core, "scope_hash": ""}
        payload["scope_hash"] = stable_hash(
            {key: value for key, value in payload.items() if key != "scope_hash"}
        )
        return ReverificationScope(**payload)


__all__ = ["ReverificationScopeClassifier"]
