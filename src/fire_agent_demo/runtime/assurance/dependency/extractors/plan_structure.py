"""Extract immutable PlanVersion ordering dependencies."""

from __future__ import annotations

from ..enums import DependencyCriticality, SourceClassification
from .common import ExtractionContext, make_candidate


class PlanStructureExtractor:
    name = "plan_structure_extractor"
    version = "1.0.0"

    def extract(self, context: ExtractionContext):
        result = []
        by_step = {str(step["step_id"]): step for step in context.steps}
        for step in context.steps:
            required_ids = sorted(
                {
                    str(item)
                    for item in (
                        list(step.get("predecessor_step_ids", []))
                        + list(step.get("dependency_step_ids", []))
                    )
                }
            )
            group_key = (
                f"PLAN_ORDER_AND:{step['step_id']}" if len(required_ids) > 1 else None
            )
            for required_step_id in required_ids:
                required_step = by_step.get(required_step_id)
                source_action = (
                    str(required_step.get("action_id"))
                    if required_step
                    else required_step_id
                )
                result.append(
                    make_candidate(
                        context,
                        extractor_name=self.name,
                        extractor_version=self.version,
                        source_record={
                            "step_id": step["step_id"],
                            "required_step_id": required_step_id,
                            "required_action_id": source_action,
                        },
                        source_contract_type="PlanVersion",
                        source_record_id=f"{step['step_id']}:{required_step_id}",
                        dependency_type="PRECONDITION",
                        dependency_source_id=source_action,
                        relation_type="DEPENDS_ON",
                        source_node_type="ACTION",
                        plan_step_id=str(step["step_id"]),
                        action_id=str(step["action_id"]),
                        logical_group_key=group_key,
                        logical_operator="AND" if group_key else "NONE",
                        is_hard=True,
                        criticality=DependencyCriticality.HIGH.value,
                        candidate_confidence=1.0 if required_step else None,
                        authority_level="escp_candidate_plan",
                        source_classification=SourceClassification.DERIVED_DETERMINISTIC.value,
                        proposed_status="VALID" if required_step else "UNKNOWN",
                    )
                )
        return tuple(result)


__all__ = ["PlanStructureExtractor"]
