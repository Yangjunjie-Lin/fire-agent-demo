"""Verified alternative assurance support discovery."""

from __future__ import annotations

from dataclasses import replace
from typing import Sequence

from ..contracts import PlanVersion
from ..contracts.common import stable_hash
from ..graph import ACTAHGraph, AssuranceStatus, LogicalOperator
from ..invalidation import InvalidationPropagationResult
from .contracts import AlternativeSupport, AlternativeSupportAnalysis


class AlternativeSupportAnalyzer:
    def analyze(
        self,
        *,
        graph: ACTAHGraph,
        plan_version: PlanVersion,
        propagation_result: InvalidationPropagationResult,
        declared_alternatives: Sequence[AlternativeSupport] = (),
    ) -> AlternativeSupportAnalysis:
        alternatives: dict[str, AlternativeSupport] = {}
        catalog_action_ids = set(graph.catalog_action_ids)
        for item in declared_alternatives:
            catalog_member = bool(
                item.action_id is None or item.action_id in catalog_action_ids
            )
            alternatives[item.alternative_id] = replace(
                item, catalog_member=catalog_member
            )
        for edge in sorted(graph.hyperedges, key=lambda item: item.hyperedge_id):
            if edge.logical_operator is not LogicalOperator.OR:
                continue
            valid_sources = [
                graph.node_map[item]
                for item in edge.source_node_ids
                if item in graph.node_map
                and graph.node_map[item].status is AssuranceStatus.VALID
            ]
            for target_id in sorted(edge.target_node_ids):
                target = graph.node_map.get(target_id)
                semantic_target = (
                    str(target.canonical_source_id) if target else target_id
                )
                for source in valid_sources:
                    identity = {
                        "edge": edge.hyperedge_id,
                        "target": semantic_target,
                        "source": source.node_id,
                    }
                    alternative_id = f"AALT_{stable_hash(identity)[:24].upper()}"
                    alternatives[alternative_id] = AlternativeSupport(
                        alternative_id=alternative_id,
                        kind="OR_ASSURANCE_BRANCH",
                        target_id=semantic_target,
                        source_object_ids=(source.node_id,),
                        action_id=None,
                        status="VALID",
                        verified=True,
                        catalog_member=True,
                        plan_version_compatible=(
                            source.plan_version_id
                            in {None, plan_version.plan_version_id}
                        ),
                        source="ACTAH_OR_GROUP",
                    )

        available = [
            item
            for item in sorted(
                alternatives.values(), key=lambda value: value.alternative_id
            )
            if item.available
        ]
        valid_supports = tuple(
            item.alternative_id for item in available if item.action_id is None
        )
        valid_actions = tuple(
            sorted({item.action_id for item in available if item.action_id is not None})
        )
        targets_with_alternatives = {item.target_id for item in available}
        affected_targets = set(propagation_result.affected_action_ids) | set(
            propagation_result.invalidated_obligation_ids
        )
        missing = tuple(sorted(affected_targets - targets_with_alternatives))
        graph_complete = not any(
            (
                graph.completeness.missing_node_types,
                graph.completeness.missing_dependency_categories,
                graph.completeness.unresolved_references,
            )
        )
        reasons: tuple[str, ...] = ()
        if available:
            reasons = tuple(
                sorted(
                    {
                        "ALTERNATIVE_ACTION_AVAILABLE"
                        if valid_actions
                        else "ALTERNATIVE_SUPPORT_AVAILABLE"
                    }
                )
            )
        draft = AlternativeSupportAnalysis(
            alternatives=tuple(
                sorted(alternatives.values(), key=lambda item: item.alternative_id)
            ),
            valid_alternative_support_ids=valid_supports,
            valid_alternative_action_ids=valid_actions,
            targets_without_valid_alternatives=missing,
            analysis_complete=graph_complete,
            reason_codes=reasons if graph_complete else ("ANALYSIS_INCOMPLETE",),
            analysis_hash="",
        )
        return replace(draft, analysis_hash=stable_hash(draft.semantic_dict()))


__all__ = ["AlternativeSupportAnalyzer"]


def compute_alternative_support_paths(
    *,
    graph: ACTAHGraph,
    plan_version: PlanVersion,
    propagation_result: InvalidationPropagationResult,
    declared_alternatives: Sequence[AlternativeSupport] = (),
) -> AlternativeSupportAnalysis:
    return AlternativeSupportAnalyzer().analyze(
        graph=graph,
        plan_version=plan_version,
        propagation_result=propagation_result,
        declared_alternatives=declared_alternatives,
    )


__all__.append("compute_alternative_support_paths")
