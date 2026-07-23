"""Extract resource, policy, catalog, index and verifier versions."""

from __future__ import annotations

from ..enums import CandidateStatus, DependencyCriticality, SourceClassification
from .common import ExtractionContext, make_candidate


class ResourceVersionExtractor:
    name = "resource_version_extractor"
    version = "1.0.0"

    def extract(self, context: ExtractionContext):
        result = []
        group_key = (
            f"RESOURCE_VERSION_AND:{context.plan.plan_version_id}"
            if len(context.source_bundle.resource_versions) > 1
            else None
        )
        for name, version in sorted(context.source_bundle.resource_versions.items()):
            dependency_type = (
                "RESOURCE"
                if name in {"RESOURCE_BUNDLE", "RULE_BUNDLE", "EVIDENCE_INDEX"}
                else "AUTHORITY"
            )
            source_id = f"{name}:{version or 'UNKNOWN'}"
            result.append(
                make_candidate(
                    context,
                    extractor_name=self.name,
                    extractor_version=self.version,
                    source_record={"name": name, "version": version},
                    source_contract_type="ResourceVersionManifest",
                    source_record_id=source_id,
                    dependency_type=dependency_type,
                    dependency_source_id=source_id,
                    relation_type="REQUIRES",
                    source_node_type="RESOURCE_VERSION",
                    target_node_type="ASSURANCE_CERTIFICATE",
                    logical_group_key=group_key,
                    logical_operator="AND" if group_key else "NONE",
                    is_hard=True,
                    criticality=DependencyCriticality.CRITICAL.value,
                    candidate_confidence=1.0 if version else None,
                    authority_level="resource_bundle_manifest",
                    source_classification=(
                        SourceClassification.AUTHORITATIVE.value
                        if version
                        else SourceClassification.UNAVAILABLE.value
                    ),
                    candidate_source_version=version,
                    snapshot_id=context.plan.based_on_snapshot_id,
                    proposed_status="VALID" if version else "UNKNOWN",
                    candidate_status=(
                        CandidateStatus.EXTRACTED.value
                        if version
                        else CandidateStatus.REQUIRES_REVIEW.value
                    ),
                    warnings=(f"{name.lower()}_version_missing",)
                    if not version
                    else (),
                )
            )
        return tuple(result)


__all__ = ["ResourceVersionExtractor"]
