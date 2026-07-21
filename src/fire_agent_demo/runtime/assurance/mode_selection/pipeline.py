"""Canonical offline Prompt 7 analysis pipeline; it performs no selected mode."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

from ..contracts import PlanVersion
from ..graph import ACTAHGraph
from ..invalidation import InvalidationPropagationResult
from .alternatives import AlternativeSupportAnalyzer
from .assumptions import GlobalAssumptionAnalyzer
from .config import ModeSelectionConfig
from .contracts import (
    AlternativeSupport,
    AlternativeSupportAnalysis,
    AssuranceCutAnalysis,
    AssuranceDominatorAnalysis,
    AssuranceModeDecision,
    GlobalAssumptionAnalysis,
    HardInvariantAnalysis,
    ImpactFeatures,
    LocalRepairFeasibility,
    SegmentAnalysis,
)
from .cuts import AssuranceCutAnalyzer
from .dominators import AssuranceDominatorAnalyzer
from .feasibility import LocalRepairFeasibilityAnalyzer
from .impact import ImpactFeatureExtractor
from .invariants import HardInvariantAnalyzer, HardInvariantContext
from .segments import AffectedSegmentDecomposer
from .selector import AssuranceModeSelector


@dataclass(frozen=True, slots=True)
class ModeSelectionAnalysisBundle:
    segment_analysis: SegmentAnalysis
    cut_analysis: AssuranceCutAnalysis
    dominator_analysis: AssuranceDominatorAnalysis
    global_assumptions: GlobalAssumptionAnalysis
    alternative_analysis: AlternativeSupportAnalysis
    hard_invariants: HardInvariantAnalysis
    impact_features: ImpactFeatures
    local_feasibility: LocalRepairFeasibility
    decision: AssuranceModeDecision


class AssuranceModeAnalysisPipeline:
    def __init__(self, config: ModeSelectionConfig | None = None) -> None:
        self.config = config or ModeSelectionConfig()

    def analyze(
        self,
        *,
        propagation_result: InvalidationPropagationResult,
        graph: ACTAHGraph,
        plan_version: PlanVersion,
        target_ids: Sequence[str] = (),
        declared_alternatives: Sequence[AlternativeSupport] = (),
        hard_invariant_context: HardInvariantContext | None = None,
        at_time: Any | None = None,
    ) -> ModeSelectionAnalysisBundle:
        segment = AffectedSegmentDecomposer().analyze(
            plan_version=plan_version, propagation_result=propagation_result
        )
        cut = AssuranceCutAnalyzer(self.config).compute_cut_sets(
            graph=graph, target_ids=target_ids
        )
        dominator = AssuranceDominatorAnalyzer(self.config).analyze(
            graph=graph, targets=target_ids
        )
        assumptions = GlobalAssumptionAnalyzer().analyze(
            propagation_result=propagation_result,
            graph=graph,
            plan_version=plan_version,
        )
        alternatives = AlternativeSupportAnalyzer().analyze(
            graph=graph,
            plan_version=plan_version,
            propagation_result=propagation_result,
            declared_alternatives=declared_alternatives,
        )
        invariants = HardInvariantAnalyzer().analyze(
            propagation_result=propagation_result,
            graph=graph,
            plan_version=plan_version,
            context=hard_invariant_context,
        )
        impact = ImpactFeatureExtractor(self.config).extract(
            propagation_result=propagation_result,
            graph=graph,
            plan_version=plan_version,
            segment_analysis=segment,
            alternative_analysis=alternatives,
        )
        feasibility = LocalRepairFeasibilityAnalyzer().analyze(
            propagation_result=propagation_result,
            plan_version=plan_version,
            segment_analysis=segment,
            cut_analysis=cut,
            dominator_analysis=dominator,
            alternative_analysis=alternatives,
            global_assumptions=assumptions,
            hard_invariants=invariants,
        )
        decision = AssuranceModeSelector(self.config).select(
            propagation_result=propagation_result,
            graph=graph,
            plan_version=plan_version,
            impact_features=impact,
            segment_analysis=segment,
            cut_analysis=cut,
            dominator_analysis=dominator,
            local_feasibility=feasibility,
            global_assumptions=assumptions,
            alternative_analysis=alternatives,
            hard_invariants=invariants,
            at_time=at_time,
        )
        return ModeSelectionAnalysisBundle(
            segment_analysis=segment,
            cut_analysis=cut,
            dominator_analysis=dominator,
            global_assumptions=assumptions,
            alternative_analysis=alternatives,
            hard_invariants=invariants,
            impact_features=impact,
            local_feasibility=feasibility,
            decision=decision,
        )


__all__ = ["AssuranceModeAnalysisPipeline", "ModeSelectionAnalysisBundle"]
