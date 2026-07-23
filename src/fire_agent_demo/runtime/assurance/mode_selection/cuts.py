"""Exact or bounded-conservative critical assurance cut-set analysis."""

from __future__ import annotations

from dataclasses import replace
from time import perf_counter
from typing import Sequence

from ..contracts.common import stable_hash
from ..graph import ACTAHGraph, AssuranceStatus
from .config import ModeSelectionConfig
from .contracts import AssuranceCutAnalysis, AssuranceCutSet, TargetCutAnalysis
from .enums import AnalysisMethod
from .graph_paths import (
    GuaranteePathEnumerator,
    is_critical,
    resolve_target_node,
    select_critical_targets,
)
from .projection import build_assurance_proof_projection


class AssuranceCutAnalyzer:
    def __init__(self, config: ModeSelectionConfig | None = None) -> None:
        self.config = config or ModeSelectionConfig()

    def _minimal_hitting_sets(
        self, paths: tuple[frozenset[str], ...]
    ) -> tuple[tuple[frozenset[str], ...], bool]:
        if not paths or any(not path for path in paths):
            return (), True
        candidates: set[frozenset[str]] = {frozenset()}
        complete = True
        for path in paths:
            next_candidates: set[frozenset[str]] = set()
            for candidate in candidates:
                if candidate & path:
                    next_candidates.add(candidate)
                    continue
                for member in sorted(path):
                    proposed = candidate | frozenset({member})
                    if (
                        self.config.max_cut_size is None
                        or len(proposed) <= self.config.max_cut_size
                    ):
                        next_candidates.add(proposed)
                    else:
                        complete = False
            ordered = sorted(
                next_candidates, key=lambda item: (len(item), tuple(sorted(item)))
            )
            minimal: list[frozenset[str]] = []
            for item in ordered:
                if not any(existing <= item for existing in minimal):
                    minimal.append(item)
            if len(minimal) > self.config.max_cut_sets_per_target:
                complete = False
                minimal = minimal[: self.config.max_cut_sets_per_target]
            candidates = set(minimal)
        return (
            tuple(
                sorted(candidates, key=lambda item: (len(item), tuple(sorted(item))))
            ),
            complete,
        )

    def compute_cut_sets(
        self,
        *,
        graph: ACTAHGraph,
        target_ids: Sequence[str] = (),
        max_cut_size: int | None = None,
    ) -> AssuranceCutAnalysis:
        started = perf_counter()
        projection = build_assurance_proof_projection(graph)
        config = (
            replace(self.config, max_cut_size=max_cut_size)
            if max_cut_size is not None
            else self.config
        )
        selected = tuple(target_ids) or select_critical_targets(graph, config)
        invalidated = {
            item.node_id
            for item in graph.nodes
            if item.status is AssuranceStatus.INVALID
        }
        visited: set[str] = set()
        targets: list[TargetCutAnalysis] = []
        all_complete = not projection.truncated
        enumeration_count = 0
        proof_path_count = 0
        for target_id in sorted(set(selected)):
            node = resolve_target_node(graph, target_id)
            if node is None:
                all_complete = False
                targets.append(
                    TargetCutAnalysis(
                        target_id=target_id,
                        target_node_id="UNRESOLVED",
                        minimal_cut_sets=(),
                        alternative_paths_remaining=0,
                        analysis_complete=False,
                        reason_codes=("ANALYSIS_INCOMPLETE",),
                    )
                )
                continue
            path_result = GuaranteePathEnumerator(graph, config).enumerate(node.node_id)
            visited.update(path_result.visited_node_ids)
            proof_path_count += len(path_result.paths)
            cuts, cuts_complete = self._minimal_hitting_sets(path_result.paths)
            complete = path_result.complete and cuts_complete
            all_complete = all_complete and complete
            enumeration_count += len(cuts)
            target_critical = is_critical(node, config)
            cut_records: list[AssuranceCutSet] = []
            for members in cuts:
                hit_count = len(members & invalidated)
                member_ids = tuple(sorted(members))
                cut_records.append(
                    AssuranceCutSet(
                        cut_id=f"ACUT_{stable_hash({'target_id': target_id, 'members': list(member_ids)})[:24].upper()}",
                        target_id=target_id,
                        member_ids=member_ids,
                        is_critical=target_critical,
                        is_invalidated=bool(members and hit_count == len(members)),
                        is_partially_hit=0 < hit_count < len(members),
                    )
                )
            remaining = sum(
                1
                for path in path_result.paths
                if path
                and all(
                    graph.node_map[item].status is AssuranceStatus.VALID
                    for item in path
                )
            )
            targets.append(
                TargetCutAnalysis(
                    target_id=target_id,
                    target_node_id=node.node_id,
                    minimal_cut_sets=tuple(cut_records),
                    alternative_paths_remaining=remaining,
                    analysis_complete=complete,
                    reason_codes=() if complete else ("ANALYSIS_INCOMPLETE",),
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
        all_complete = all_complete and graph_structure_complete
        draft = AssuranceCutAnalysis(
            targets=tuple(targets),
            analysis_method=(
                AnalysisMethod.EXACT.value
                if all_complete
                else AnalysisMethod.BOUNDED_CONSERVATIVE.value
            ),
            analysis_complete=all_complete,
            graph_fingerprint=graph.fingerprint(),
            target_subgraph_size=len(visited),
            cut_enumeration_count=enumeration_count,
            proof_path_count=proof_path_count,
            latency_ms=round((perf_counter() - started) * 1000, 6),
            reason_codes=() if all_complete else ("ANALYSIS_INCOMPLETE",),
            analysis_hash="",
        )
        return replace(draft, analysis_hash=stable_hash(draft.semantic_dict()))


__all__ = ["AssuranceCutAnalyzer"]


def compute_critical_assurance_cuts(
    graph: ACTAHGraph,
    *,
    target_ids: Sequence[str] = (),
    config: ModeSelectionConfig | None = None,
) -> AssuranceCutAnalysis:
    return AssuranceCutAnalyzer(config).compute_cut_sets(
        graph=graph, target_ids=target_ids
    )


__all__.append("compute_critical_assurance_cuts")
