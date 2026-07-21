"""Extract reviewed, explicitly action-linked evidence without retrieval promotion."""

from __future__ import annotations

from ..enums import CandidateStatus, DependencyCriticality, SourceClassification
from .common import (
    ExtractionContext,
    confidence,
    make_candidate,
    source_version,
    string_values,
    text,
)


class EvidenceRegistryExtractor:
    name = "evidence_registry_extractor"
    version = "1.0.0"

    def extract(self, context: ExtractionContext):
        result = []
        explicit = {
            (
                str(item.get("dependency_source_id")),
                str(item.get("action_id")),
                str(item.get("relation_type")),
            )
            for item in context.source_bundle.explicit_dependencies
            if item.get("dependency_type") == "EVIDENCE"
        }
        for evidence in context.source_bundle.evidence_registry:
            evidence_id = text(
                evidence.get("evidence_id")
                or evidence.get("chunk_id")
                or evidence.get("id")
            )
            if evidence_id is None:
                continue
            binding = (
                evidence.get("support_binding")
                if isinstance(evidence.get("support_binding"), dict)
                else {}
            )
            review = str(evidence.get("review_status") or "").lower()
            authority = text(evidence.get("authority"))
            classification = (
                SourceClassification.AUTHORITATIVE.value
                if authority
                and review in {"reviewed", "verified", "approved", "accepted"}
                else SourceClassification.CANDIDATE_ONLY.value
            )
            supports = string_values(
                evidence.get("supports") or evidence.get("supported_action_ids")
            )
            contradicts = string_values(
                evidence.get("contradicts") or evidence.get("contradicted_action_ids")
            )
            bound = text(
                evidence.get("target_action_id") or evidence.get("bound_action_id")
            )
            entailment = str(
                binding.get("entailment_status")
                or evidence.get("entailment_status")
                or evidence.get("stance")
                or ""
            ).lower()
            if bound and not supports and not contradicts:
                if entailment == "supports" or binding.get("entails") is True:
                    supports = (bound,)
                elif entailment in {"contradicts", "contradicted"} or binding.get(
                    "contradicted"
                ):
                    contradicts = (bound,)
                else:
                    supports = (bound,)
                    classification = SourceClassification.CANDIDATE_ONLY.value
            group = (
                evidence.get("logical_group")
                if isinstance(evidence.get("logical_group"), dict)
                else {}
            )
            group_key = text(group.get("key") or evidence.get("logical_group_key"))
            operator = str(
                group.get("operator") or evidence.get("logical_operator") or "NONE"
            ).upper()
            threshold = (
                group.get("threshold")
                if isinstance(group.get("threshold"), dict)
                else None
            )
            for relation, action_ids in (
                ("SUPPORTS", supports),
                ("CONTRADICTS", contradicts),
            ):
                for raw_action_id in action_ids:
                    action_id = context.source_bundle.aliases.get(
                        raw_action_id, raw_action_id
                    )
                    for step in context.steps_for_action(action_id):
                        if (evidence_id, action_id, relation) in explicit:
                            continue
                        contradicted = relation == "CONTRADICTS" or bool(
                            evidence.get("contradiction_group")
                            or binding.get("contradicted")
                        )
                        status = "CONFLICTED" if contradicted else "VALID"
                        candidate_status = (
                            CandidateStatus.REQUIRES_REVIEW.value
                            if classification
                            != SourceClassification.AUTHORITATIVE.value
                            else CandidateStatus.EXTRACTED.value
                        )
                        result.append(
                            make_candidate(
                                context,
                                extractor_name=self.name,
                                extractor_version=self.version,
                                source_record=evidence,
                                source_contract_type="EvidenceRegistry",
                                source_record_id=evidence_id,
                                dependency_type="EVIDENCE",
                                dependency_source_id=evidence_id,
                                relation_type=relation,
                                source_node_type="EVIDENCE",
                                plan_step_id=str(step["step_id"]),
                                action_id=action_id,
                                logical_group_key=group_key,
                                logical_operator=operator if group_key else "NONE",
                                threshold_spec=threshold,
                                is_hard=bool(evidence.get("is_hard")),
                                criticality=(
                                    DependencyCriticality.HIGH.value
                                    if evidence.get("is_hard")
                                    else DependencyCriticality.MEDIUM.value
                                ),
                                candidate_confidence=confidence(
                                    binding,
                                    "entailment_confidence",
                                    "relevance",
                                )
                                or confidence(
                                    evidence,
                                    "entailment_score",
                                    "score",
                                    "authority_score",
                                ),
                                authority_level=authority,
                                source_classification=classification,
                                valid_from=text(
                                    evidence.get("timestamp")
                                    or evidence.get("effective_from")
                                ),
                                valid_until=text(evidence.get("valid_until")),
                                candidate_source_version=source_version(evidence),
                                proposed_status=status,
                                candidate_status=candidate_status,
                                warnings=("retrieval_not_validated_as_support",)
                                if candidate_status
                                == CandidateStatus.REQUIRES_REVIEW.value
                                else (),
                            )
                        )
        return tuple(result)


__all__ = ["EvidenceRegistryExtractor"]
