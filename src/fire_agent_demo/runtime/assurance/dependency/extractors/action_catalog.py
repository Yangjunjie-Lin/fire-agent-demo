"""Extract catalog-owned mandatory, forbidden, resource and confirmation facts."""

from __future__ import annotations

from ..enums import DependencyCriticality, SourceClassification
from .common import ExtractionContext, make_candidate, string_values, text


class ActionCatalogExtractor:
    name = "action_catalog_extractor"
    version = "1.0.0"

    def extract(self, context: ExtractionContext):
        result = []
        selected = {str(step.get("action_id")) for step in context.steps}
        for step in context.steps:
            action_id = str(step["action_id"])
            action = context.catalog.get(action_id)
            if action is None:
                result.append(
                    make_candidate(
                        context,
                        extractor_name=self.name,
                        extractor_version=self.version,
                        source_record={"action_id": action_id, "exists": False},
                        source_contract_type="ActionCatalog",
                        source_record_id=action_id,
                        dependency_type="AUTHORITY",
                        dependency_source_id=f"CATALOG_ACTION:{action_id}",
                        relation_type="REQUIRES",
                        source_node_type="RESOURCE_VERSION",
                        plan_step_id=str(step["step_id"]),
                        action_id=action_id,
                        is_hard=True,
                        criticality=DependencyCriticality.CRITICAL.value,
                        authority_level="action_catalog",
                        source_classification=SourceClassification.UNAVAILABLE.value,
                        proposed_status="UNKNOWN",
                        warnings=("catalog_action_missing",),
                    )
                )
                continue
            for resource_id in string_values(action.get("allowed_resources")):
                result.append(
                    make_candidate(
                        context,
                        extractor_name=self.name,
                        extractor_version=self.version,
                        source_record=action,
                        source_contract_type="ActionCatalog",
                        source_record_id=action_id,
                        dependency_type="RESOURCE",
                        dependency_source_id=resource_id,
                        relation_type="REQUIRES",
                        source_node_type="RESOURCE_VERSION",
                        plan_step_id=str(step["step_id"]),
                        action_id=action_id,
                        is_hard=True,
                        criticality=DependencyCriticality.HIGH.value,
                        authority_level="action_catalog",
                        source_classification=SourceClassification.AUTHORITATIVE.value,
                        candidate_source_version=text(action.get("catalog_version")),
                        proposed_status="VALID",
                    )
                )
            for index, condition in enumerate(action.get("prohibited_when", [])):
                if not isinstance(condition, dict):
                    continue
                source_id = text(condition.get("id") or condition.get("condition_id"))
                if source_id is None:
                    source_id = f"CATALOG_PROHIBITION:{action_id}:{index}"
                result.append(
                    make_candidate(
                        context,
                        extractor_name=self.name,
                        extractor_version=self.version,
                        source_record=condition,
                        source_contract_type="ActionCatalogProhibition",
                        source_record_id=source_id,
                        dependency_type="PRECONDITION",
                        dependency_source_id=source_id,
                        relation_type="BLOCKS",
                        source_node_type="PRECONDITION",
                        plan_step_id=str(step["step_id"]),
                        action_id=action_id,
                        logical_group_key=f"CATALOG_NOT:{step['step_id']}:{source_id}",
                        logical_operator="NOT",
                        is_hard=True,
                        criticality=DependencyCriticality.CRITICAL.value,
                        authority_level="action_catalog",
                        source_classification=SourceClassification.AUTHORITATIVE.value,
                        proposed_status=(
                            "INVALID" if condition.get("active") is True else "VALID"
                        ),
                    )
                )
        for action_id in sorted(set(context.normalized.mandatory_actions)):
            result.append(
                make_candidate(
                    context,
                    extractor_name=self.name,
                    extractor_version=self.version,
                    source_record={
                        "action_id": action_id,
                        "selected": action_id in selected,
                    },
                    source_contract_type="DecisionEnvelope",
                    source_record_id=f"MANDATORY_ACTION:{action_id}",
                    dependency_type="RELEASE_OBLIGATION",
                    dependency_source_id=f"MANDATORY_ACTION:{action_id}",
                    relation_type="REQUIRES",
                    source_node_type="RELEASE_OBLIGATION",
                    target_node_type="ASSURANCE_CERTIFICATE",
                    is_hard=True,
                    criticality=DependencyCriticality.CRITICAL.value,
                    authority_level="escp_verified",
                    source_classification=SourceClassification.AUTHORITATIVE.value,
                    proposed_status="VALID" if action_id in selected else "INVALID",
                )
            )
        for kind, values in (
            ("FORBIDDEN_ACTION", context.normalized.forbidden_actions),
            ("BLOCKED_ACTION", context.normalized.blocked_actions),
        ):
            for action_id in sorted(set(values)):
                active = action_id in selected
                source_id = f"{kind}:{action_id}"
                result.append(
                    make_candidate(
                        context,
                        extractor_name=self.name,
                        extractor_version=self.version,
                        source_record={"action_id": action_id, "selected": active},
                        source_contract_type="DecisionEnvelope",
                        source_record_id=source_id,
                        dependency_type="RELEASE_OBLIGATION",
                        dependency_source_id=source_id,
                        relation_type="BLOCKS",
                        source_node_type="RELEASE_OBLIGATION",
                        target_node_type="ASSURANCE_CERTIFICATE",
                        logical_group_key=f"NOT:{source_id}",
                        logical_operator="NOT",
                        is_hard=True,
                        criticality=DependencyCriticality.CRITICAL.value,
                        authority_level="escp_verified",
                        source_classification=SourceClassification.AUTHORITATIVE.value,
                        proposed_status="INVALID" if active else "VALID",
                    )
                )
        return tuple(result)


__all__ = ["ActionCatalogExtractor"]
