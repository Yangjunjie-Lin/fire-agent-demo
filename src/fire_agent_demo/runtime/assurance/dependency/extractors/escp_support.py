"""Use the Prompt 3 explicit adapter as the canonical ESCP-support extractor."""

from __future__ import annotations

from ..enums import CandidateStatus, SourceClassification
from .common import ExtractionContext, make_candidate


_SOURCE_NODE_TYPES = {
    "RULE": "RULE",
    "EVIDENCE": "EVIDENCE",
    "STATE": "DYNAMIC_STATE",
}


class ESCPSupportExtractor:
    name = "escp_support_extractor"
    version = "1.0.0"

    def extract(self, context: ExtractionContext):
        result = []
        for payload in context.source_bundle.explicit_dependencies:
            dependency_type = str(payload.get("dependency_type") or "")
            if dependency_type not in _SOURCE_NODE_TYPES:
                continue
            status = str(payload.get("current_status") or "UNKNOWN")
            result.append(
                make_candidate(
                    context,
                    extractor_name=self.name,
                    extractor_version=self.version,
                    source_record=payload,
                    source_contract_type="Prompt3ExplicitPlanDependency",
                    source_record_id=str(payload.get("dependency_id") or "UNKNOWN"),
                    dependency_type=dependency_type,
                    dependency_source_id=str(
                        payload.get("dependency_source_id") or "UNKNOWN"
                    ),
                    relation_type=str(payload.get("relation_type") or "SUPPORTS"),
                    source_node_type=_SOURCE_NODE_TYPES[dependency_type],
                    plan_step_id=payload.get("plan_step_id"),
                    action_id=payload.get("action_id"),
                    logical_group_key=payload.get("logical_group_id"),
                    logical_operator=str(payload.get("logical_operator") or "NONE"),
                    is_hard=bool(payload.get("is_hard")),
                    criticality=str(payload.get("criticality") or "MEDIUM").upper(),
                    candidate_confidence=payload.get("confidence"),
                    authority_level=payload.get("authority_level"),
                    source_classification=SourceClassification.DERIVED_DETERMINISTIC.value,
                    valid_from=payload.get("valid_from"),
                    valid_until=payload.get("valid_until"),
                    candidate_source_version=payload.get("source_version"),
                    snapshot_id=payload.get("snapshot_id"),
                    proposed_status=status,
                    candidate_status=(
                        CandidateStatus.REQUIRES_REVIEW.value
                        if status == "UNKNOWN"
                        else CandidateStatus.EXTRACTED.value
                    ),
                    warnings=("legacy_explicit_adapter_input",),
                    provenance_extra={"compatibility_role": "extractor_input"},
                )
            )
        return tuple(result)


__all__ = ["ESCPSupportExtractor"]
