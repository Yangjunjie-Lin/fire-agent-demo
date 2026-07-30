"""Assurance-path dominator analysis, distinct from control-flow dominators."""

from __future__ import annotations

from dataclasses import replace
from time import perf_counter
from typing import Sequence

from ..contracts.common import stable_hash
from ..graph import ACTAHGraph, ACTAHNodeType, AssuranceStatus
from .config import ModeSelectionConfig
from .contracts import AssuranceDominatorAnalysis, TargetDominatorResult
from .enums import AnalysisMethod
from .graph_paths import (
    GuaranteePathEnumerator,
    is_critical,
    resolve_target_node,
    select_critical_targets,
)
from .projection import build_assurance_proof_projection


class AssuranceDominatorAnalyzer:
    def __init__(self, config: ModeSelectionConfig | None = None) -> None:
        self.config = config or ModeSelectionConfig()

    def analyze(
        self, *, graph: ACTAHGraph, targets: Sequence[str] = ()
    ) -> AssuranceDominatorAnalysis:
        started = perf_counter()
        projection = build_assurance_proof_projection(graph)
        selected = tuple(targets) or select_critical_targets(graph, self.config)
        results: list[TargetDominatorResult] = []
        complete = not projection.truncated
        traversal_count = 0
        visited: set[str] = set()
        excluded_types = {ACTAHNodeType.EVENT}
        for target_id in sorted(set(selected)):
            target = resolve_target_node(graph, target_id)
            if target is None:
                complete = False
                results.append(
                    TargetDominatorResult(
                        target_id=target_id,
                        target_node_id="UNRESOLVED",
                        dominator_ids=(),
                        critical_dominator_ids=(),
                        invalidated_dominator_ids=(),
                        dominator_scope=(),
                        analysis_complete=False,
                        reason_codes=("ANALYSIS_INCOMPLETE",),
                    )
                )
                continue
            path_result = GuaranteePathEnumerator(graph, self.config).enumerate(
                target.node_id
            )
            complete = complete and path_result.complete
            traversal_count += path_result.traversal_count
            visited.update(path_result.visited_node_ids)
            if path_result.paths:
                intersection = set(path_result.paths[0])
                for path in path_result.paths[1:]:
                    intersection.intersection_update(path)
            else:
                intersection = set()
            dominators = tuple(
                sorted(
                    item
                    for item in intersection
                    if item in graph.node_map
                    and graph.node_map[item].node_type not in excluded_types
                )
            )
            critical = dominators if is_critical(target, self.config) else ()
            invalidated = tuple(
                item
                for item in dominators
                if graph.node_map[item].status is AssuranceStatus.INVALID
            )
            results.append(
                TargetDominatorResult(
                    target_id=target_id,
                    target_node_id=target.node_id,
                    dominator_ids=dominators,
                    critical_dominator_ids=critical,
                    invalidated_dominator_ids=invalidated,
                    dominator_scope=tuple(sorted(path_result.visited_node_ids)),
                    analysis_complete=path_result.complete,
                    reason_codes=()
                    if path_result.complete
                    else ("ANALYSIS_INCOMPLETE",),
                )
            )
        graph_structure_complete = not any(
            (
                graph.completeness.missing_node_types,
                graph.completeness.missing_dependency_categories,
                graph.completeness.unresolved_references,
                graph.completeness.logical_violations,
            )
        )
        complete = complete and graph_structure_complete
        draft = AssuranceDominatorAnalysis(
            targets=tuple(results),
            analysis_method=(
                AnalysisMethod.EXACT.value
                if complete
                else AnalysisMethod.BOUNDED_CONSERVATIVE.value
            ),
            analysis_complete=complete,
            graph_fingerprint=graph.fingerprint(),
            traversal_count=traversal_count,
            target_subgraph_size=len(visited),
            latency_ms=round((perf_counter() - started) * 1000, 6),
            reason_codes=() if complete else ("ANALYSIS_INCOMPLETE",),
            analysis_hash="",
        )
        return replace(draft, analysis_hash=stable_hash(draft.semantic_dict()))


__all__ = ["AssuranceDominatorAnalyzer"]


def compute_assurance_dominators(
    graph: ACTAHGraph,
    *,
    targets: Sequence[str] = (),
    config: ModeSelectionConfig | None = None,
) -> AssuranceDominatorAnalysis:
    return AssuranceDominatorAnalyzer(config).analyze(graph=graph, targets=targets)


__all__.append("compute_assurance_dominators")
