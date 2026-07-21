"""Extract existing Safety/HITL/Final Gate release obligations only."""

from __future__ import annotations

from ..enums import CandidateStatus, DependencyCriticality, SourceClassification
from .common import ExtractionContext, make_candidate, text


_POSITIVE = {
    "SAFETY_PASSED": "safety_passed",
    "HITL_COMPLETE": "hitl_complete",
    "PROOF_COMPLETE": "proof_complete",
    "MANDATORY_ACTIONS_PRESENT": "mandatory_actions_present",
    "PLAN_ORDERING_VALID": "plan_ordering_valid",
    "FINAL_GATE_RELEASED": "final_gate_released",
}

_NEGATED = {
    "NO_BLOCKED_ACTION": "blocked_actions_absent",
    "FORBIDDEN_ACTIONS_ABSENT": "forbidden_actions_absent",
}


class ReleasePolicyExtractor:
    name = "release_policy_extractor"
    version = "1.0.0"

    def extract(self, context: ExtractionContext):
        result = []
        policy = context.source_bundle.release_policy
        if not policy.get("policy_schema_version"):
            return ()
        version = text(policy.get("source_version"))
        and_group = f"RELEASE_AND:{context.plan.plan_version_id}"
        for source_id, field in _POSITIVE.items():
            value = policy.get(field)
            status = (
                "VALID" if value is True else "INVALID" if value is False else "UNKNOWN"
            )
            result.append(
                make_candidate(
                    context,
                    extractor_name=self.name,
                    extractor_version=self.version,
                    source_record={
                        "field": field,
                        "value": value,
                        "policy": policy.get("policy_schema_version"),
                    },
                    source_contract_type="ExistingReleasePolicy",
                    source_record_id=source_id,
                    dependency_type="RELEASE_OBLIGATION",
                    dependency_source_id=source_id,
                    relation_type="REQUIRES",
                    source_node_type="RELEASE_OBLIGATION",
                    target_node_type="ASSURANCE_CERTIFICATE",
                    logical_group_key=and_group,
                    logical_operator="AND",
                    is_hard=True,
                    criticality=DependencyCriticality.CRITICAL.value,
                    candidate_confidence=1.0 if value is not None else None,
                    authority_level="final_gate_authority",
                    source_classification=SourceClassification.AUTHORITATIVE.value,
                    candidate_source_version=version,
                    snapshot_id=context.plan.based_on_snapshot_id,
                    proposed_status=status,
                    candidate_status=(
                        CandidateStatus.REQUIRES_REVIEW.value
                        if value is None
                        else CandidateStatus.EXTRACTED.value
                    ),
                    warnings=(f"release_obligation_{field}_unknown",)
                    if value is None
                    else (),
                )
            )
        for source_id, field in _NEGATED.items():
            value = policy.get(field)
            status = (
                "VALID" if value is True else "INVALID" if value is False else "UNKNOWN"
            )
            result.append(
                make_candidate(
                    context,
                    extractor_name=self.name,
                    extractor_version=self.version,
                    source_record={
                        "field": field,
                        "value": value,
                        "policy": policy.get("policy_schema_version"),
                    },
                    source_contract_type="ExistingReleasePolicy",
                    source_record_id=source_id,
                    dependency_type="RELEASE_OBLIGATION",
                    dependency_source_id=source_id,
                    relation_type="BLOCKS",
                    source_node_type="RELEASE_OBLIGATION",
                    target_node_type="ASSURANCE_CERTIFICATE",
                    logical_group_key=f"RELEASE_NOT:{source_id}",
                    logical_operator="NOT",
                    is_hard=True,
                    criticality=DependencyCriticality.CRITICAL.value,
                    candidate_confidence=1.0 if value is not None else None,
                    authority_level="final_gate_authority",
                    source_classification=SourceClassification.AUTHORITATIVE.value,
                    candidate_source_version=version,
                    snapshot_id=context.plan.based_on_snapshot_id,
                    proposed_status=status,
                    candidate_status=(
                        CandidateStatus.REQUIRES_REVIEW.value
                        if value is None
                        else CandidateStatus.EXTRACTED.value
                    ),
                )
            )
        return tuple(result)


__all__ = ["ReleasePolicyExtractor"]
