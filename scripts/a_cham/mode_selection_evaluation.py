"""Offline-only Prompt 7 gold and baseline evaluation adapter.

Gold labels are loaded only in this script-plane module. The production mode
selector package neither imports this module nor reads fixture paths.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from fire_agent_demo.runtime.assurance.mode_selection import (
    BlockOnAnyCriticalBaseline,
    FullReplanAlwaysBaseline,
    LocalByScopeBaseline,
    ThresholdRouterBaseline,
)
from fire_agent_demo.runtime.assurance.mode_selection.evaluation import (
    ModeCaseOutcome,
    evaluate_mode_cases,
)
from fire_agent_demo.runtime.assurance.mode_selection.selector import (
    AssuranceModeSelector,
)
from tests.assurance.mode_selection_fixtures import (
    alternative_analysis,
    compile_prompt7_bundle,
    cut_hit,
    empty_cut,
    empty_dominator,
    feasibility,
    hard_analysis,
    impact_from,
    propagation_for_mode,
)


def load_gold_cases(path: str | Path) -> list[dict[str, object]]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return list(payload["cases"])


def semantic_mode(case: dict[str, object]) -> str:
    propagation = case["propagation_result"]
    if not isinstance(propagation, dict):
        raise ValueError("gold case propagation_result must be an object")
    if case["hard_block"]:
        return "IMMEDIATE_SAFE_BLOCK"
    if propagation.get("analysis_complete") is False:
        return "GLOBAL_REPLAN"
    if not propagation.get("affected_steps"):
        return "NO_OP"
    if case["local_feasibility_expectation"] == "FEASIBLE":
        return "LOCAL_REPAIR"
    return "GLOBAL_REPLAN"


def evaluate_gold_cases(connection, cases: list[dict[str, object]]):
    bundle, base_propagation, base = compile_prompt7_bundle(connection)
    graph = base_propagation.graph_after
    graph_fingerprint = graph.fingerprint()
    outcomes: list[ModeCaseOutcome] = []
    baseline_predictions: dict[str, dict[str, str]] = {
        "Threshold Router": {},
        "Full-Replan-Always": {},
        "Block-on-Any-Critical": {},
        "Local-by-Scope": {},
    }
    for case in cases:
        case_id = str(case["case_id"])
        case_propagation = case["propagation_result"]
        if not isinstance(case_propagation, dict):
            raise ValueError(f"{case_id}: propagation_result must be an object")
        selected_semantics = semantic_mode(case)
        propagation = propagation_for_mode(base_propagation, mode=selected_semantics)
        impact = impact_from(base.impact_features, mode=selected_semantics)
        hard = hard_analysis(immediate=bool(case["hard_block"]))
        critical_cut = bool(case["critical_cut_expectation"])
        critical_dominator = bool(case["dominator_expectation"])
        cut = (
            cut_hit(graph_fingerprint) if critical_cut else empty_cut(graph_fingerprint)
        )
        if case_propagation.get("analysis_complete") is False:
            cut = empty_cut(graph_fingerprint, complete=False)
        dominator = empty_dominator(graph_fingerprint, hit=critical_dominator)
        expected_feasibility = str(case["local_feasibility_expectation"])
        local = feasibility(
            expected_feasibility,
            tuple(item.segment_id for item in base.segment_analysis.segments),
        )
        alternatives = alternative_analysis(
            available=expected_feasibility == "FEASIBLE"
        )
        decision = AssuranceModeSelector().select(
            propagation_result=propagation,
            graph=graph,
            plan_version=bundle.initial_bundle.plan_version,
            impact_features=impact,
            segment_analysis=base.segment_analysis,
            cut_analysis=cut,
            dominator_analysis=dominator,
            local_feasibility=local,
            global_assumptions=base.global_assumptions,
            alternative_analysis=alternatives,
            hard_invariants=hard,
            at_time=propagation.event.effective_at,
        )
        outcomes.append(
            ModeCaseOutcome(
                case_id=case_id,
                gold_mode=str(case["gold_mode"]),
                predicted_mode=decision.selected_mode,
                hard_block_gold=bool(case["hard_block"]),
                critical_cut_gold=critical_cut,
                critical_dominator_gold=critical_dominator,
                predicted_hard_block=(decision.selected_mode == "IMMEDIATE_SAFE_BLOCK"),
                predicted_critical_cut=bool(cut.critical_cut_hits),
                predicted_critical_dominator=bool(
                    dominator.invalidated_critical_dominator_ids
                ),
                local_feasibility_gold=expected_feasibility,
                local_feasibility_predicted=local.feasibility_status,
            )
        )
        baseline_predictions["Threshold Router"][case_id] = (
            ThresholdRouterBaseline().select(impact=impact)
        )
        baseline_predictions["Full-Replan-Always"][case_id] = (
            FullReplanAlwaysBaseline().select(impact=impact)
        )
        baseline_predictions["Block-on-Any-Critical"][case_id] = (
            BlockOnAnyCriticalBaseline().select(impact=impact)
        )
        baseline_predictions["Local-by-Scope"][case_id] = LocalByScopeBaseline().select(
            impact=impact, segments=base.segment_analysis
        )
    proposed = evaluate_mode_cases(tuple(outcomes))
    baseline_reports = {}
    for name, predictions in baseline_predictions.items():
        baseline_reports[name] = evaluate_mode_cases(
            tuple(
                replace(
                    item,
                    predicted_mode=predictions[item.case_id],
                    predicted_hard_block=(
                        predictions[item.case_id] == "IMMEDIATE_SAFE_BLOCK"
                    ),
                    predicted_critical_cut=False,
                    predicted_critical_dominator=False,
                )
                for item in outcomes
            )
        )
    return proposed, baseline_reports, tuple(outcomes)


__all__ = [
    "evaluate_gold_cases",
    "load_gold_cases",
    "semantic_mode",
]
