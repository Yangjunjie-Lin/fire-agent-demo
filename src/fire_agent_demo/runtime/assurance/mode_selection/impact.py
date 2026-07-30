"""Deterministic structural impact-feature extraction."""

from __future__ import annotations

from dataclasses import replace

from ..contracts import PlanVersion
from ..contracts.common import stable_hash
from ..graph import ACTAHGraph, ACTAHNodeType
from ..invalidation import InvalidationPropagationResult
from .config import ModeSelectionConfig
from .contracts import AlternativeSupportAnalysis, ImpactFeatures, SegmentAnalysis
from .graph_paths import is_critical


class ImpactFeatureExtractor:
    def __init__(self, config: ModeSelectionConfig | None = None) -> None:
        self.config = config or ModeSelectionConfig()

    def extract(
        self,
        *,
        propagation_result: InvalidationPropagationResult,
        graph: ACTAHGraph,
        plan_version: PlanVersion,
        segment_analysis: SegmentAnalysis,
        alternative_analysis: AlternativeSupportAnalysis,
    ) -> ImpactFeatures:
        action_nodes = {
            str(item.canonical_source_id): item
            for item in graph.nodes
            if item.node_type is ACTAHNodeType.ACTION and item.canonical_source_id
        }
        critical_actions = {
            action_id
            for action_id, node in action_nodes.items()
            if is_critical(node, self.config)
        }
        obligation_nodes = {
            str(item.canonical_source_id): item
            for item in graph.nodes
            if item.node_type
            in {ACTAHNodeType.SAFETY_OBLIGATION, ACTAHNodeType.RELEASE_OBLIGATION}
            and item.canonical_source_id
        }
        affected_obligations = (
            set(propagation_result.invalidated_obligation_ids)
            | set(propagation_result.unknown_obligation_ids)
            | set(propagation_result.conflicted_obligation_ids)
        )
        critical_obligations = {
            item
            for item in affected_obligations
            if item in obligation_nodes
            and is_critical(obligation_nodes[item], self.config)
        }
        release_loss = (
            any(
                item in obligation_nodes
                and obligation_nodes[item].node_type is ACTAHNodeType.RELEASE_OBLIGATION
                for item in affected_obligations
            )
            or propagation_result.release_eligibility_changed
        )
        critical_certificate_ids = {
            str(item.canonical_source_id)
            for item in graph.nodes
            if item.node_type is ACTAHNodeType.ASSURANCE_CERTIFICATE
            and item.canonical_source_id
            and is_critical(item, self.config)
        }
        all_affected_steps = set(propagation_result.affected_plan_step_ids) | set(
            propagation_result.affected_downstream_step_ids
        )
        plan_action_ids = {str(item["action_id"]) for item in plan_version.plan_steps}
        executing = set(propagation_result.currently_executing_plan_step_ids)
        next_candidates = [
            item
            for item in plan_version.plan_steps
            if str(item["step_id"]) in set(propagation_result.future_plan_step_ids)
        ]
        next_candidates.sort(
            key=lambda item: (int(item["ordinal"]), str(item["step_id"]))
        )
        next_step_id = str(next_candidates[0]["step_id"]) if next_candidates else None
        event = propagation_result.event
        subject = event.subject_id.upper()
        resource_change = event.event_type == "RESOURCE_VERSION_CHANGED"
        components = {
            key
            for key, values in {
                "actions": propagation_result.affected_action_ids,
                "steps": all_affected_steps,
                "obligations": affected_obligations,
                "certificates": (
                    *propagation_result.revoked_certificate_ids,
                    *propagation_result.recheck_required_certificate_ids,
                ),
                "release": ("release",)
                if propagation_result.release_eligibility_changed
                else (),
            }.items()
            if values
        }
        draft = ImpactFeatures(
            hard_block_detected=propagation_result.hard_block_detected,
            critical_assurance_lost=propagation_result.critical_assurance_lost,
            affected_action_count=len(propagation_result.affected_action_ids),
            critical_affected_action_count=len(
                set(propagation_result.affected_action_ids) & critical_actions
            ),
            affected_step_count=len(all_affected_steps),
            affected_downstream_count=len(
                propagation_result.affected_downstream_step_ids
            ),
            affected_step_ratio=(
                len(all_affected_steps) / len(plan_version.plan_steps)
                if plan_version.plan_steps
                else 0.0
            ),
            affected_action_ratio=(
                len(set(propagation_result.affected_action_ids)) / len(plan_action_ids)
                if plan_action_ids
                else 0.0
            ),
            affected_components_count=len(components),
            independent_affected_regions=segment_analysis.independent_affected_regions,
            contiguous_affected_segments=len(segment_analysis.segments),
            invalidated_obligation_count=len(affected_obligations),
            critical_obligation_loss_count=len(critical_obligations),
            release_obligation_loss=release_loss,
            revoked_certificate_count=len(propagation_result.revoked_certificate_ids),
            critical_certificate_revoked=bool(
                set(propagation_result.revoked_certificate_ids)
                & critical_certificate_ids
            ),
            recheck_required_certificate_count=len(
                propagation_result.recheck_required_certificate_ids
            ),
            valid_alternative_support_count=len(
                alternative_analysis.valid_alternative_support_ids
            ),
            valid_alternative_action_count=len(
                alternative_analysis.valid_alternative_action_ids
            ),
            unknown_critical_count=(
                len(propagation_result.unresolved_unknowns)
                if propagation_result.critical_assurance_lost
                else 0
            ),
            conflicted_critical_count=(
                len(propagation_result.unresolved_conflicts)
                if propagation_result.critical_assurance_lost
                else 0
            ),
            resource_bundle_changed=resource_change
            and not any(token in subject for token in ("POLICY", "RULE", "CATALOG")),
            policy_bundle_changed=resource_change and "POLICY" in subject,
            rule_bundle_changed=(
                event.event_type == "RULE_SUPERSEDED"
                or (resource_change and "RULE" in subject)
            ),
            action_catalog_changed=resource_change and "CATALOG" in subject,
            currently_executing_action_affected=bool(executing & all_affected_steps),
            next_executable_action_affected=bool(
                next_step_id is not None and next_step_id in all_affected_steps
            ),
            feature_hash="",
        )
        return replace(draft, feature_hash=stable_hash(draft.semantic_dict()))


__all__ = ["ImpactFeatureExtractor"]
