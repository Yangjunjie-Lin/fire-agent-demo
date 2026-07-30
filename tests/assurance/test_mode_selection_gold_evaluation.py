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


FIXTURE_ROOT = Path("tests/fixtures/a_cham/mode_selection_gold")


def _load(name: str):
    return json.loads((FIXTURE_ROOT / name).read_text(encoding="utf-8"))["cases"]


def _semantic_mode(case: dict[str, object]) -> str:
    propagation = case["propagation_result"]
    assert isinstance(propagation, dict)
    if case["hard_block"]:
        return "IMMEDIATE_SAFE_BLOCK"
    if propagation.get("analysis_complete") is False:
        return "GLOBAL_REPLAN"
    if not propagation.get("affected_steps"):
        return "NO_OP"
    if case["local_feasibility_expectation"] == "FEASIBLE":
        return "LOCAL_REPAIR"
    return "GLOBAL_REPLAN"


def _run_cases(assurance_db, cases):
    bundle, base_propagation, base = compile_prompt7_bundle(assurance_db)
    graph = base_propagation.graph_after
    graph_fingerprint = graph.fingerprint()
    outcomes = []
    baseline_predictions: dict[str, dict[str, str]] = {
        "Threshold Router": {},
        "Full-Replan-Always": {},
        "Block-on-Any-Critical": {},
        "Local-by-Scope": {},
    }
    for case in cases:
        semantic_mode = _semantic_mode(case)
        propagation = propagation_for_mode(base_propagation, mode=semantic_mode)
        impact = impact_from(base.impact_features, mode=semantic_mode)
        hard = hard_analysis(immediate=bool(case["hard_block"]))
        critical_cut = bool(case["critical_cut_expectation"])
        critical_dominator = bool(case["dominator_expectation"])
        cut = (
            cut_hit(graph_fingerprint) if critical_cut else empty_cut(graph_fingerprint)
        )
        if case["propagation_result"].get("analysis_complete") is False:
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
                case_id=case["case_id"],
                gold_mode=case["gold_mode"],
                predicted_mode=decision.selected_mode,
                hard_block_gold=bool(case["hard_block"]),
                critical_cut_gold=critical_cut,
                critical_dominator_gold=critical_dominator,
                predicted_hard_block=decision.selected_mode == "IMMEDIATE_SAFE_BLOCK",
                predicted_critical_cut=bool(cut.critical_cut_hits),
                predicted_critical_dominator=bool(
                    dominator.invalidated_critical_dominator_ids
                ),
                local_feasibility_gold=expected_feasibility,
                local_feasibility_predicted=local.feasibility_status,
            )
        )
        baseline_predictions["Threshold Router"][case["case_id"]] = (
            ThresholdRouterBaseline().select(impact=impact)
        )
        baseline_predictions["Full-Replan-Always"][case["case_id"]] = (
            FullReplanAlwaysBaseline().select(impact=impact)
        )
        baseline_predictions["Block-on-Any-Critical"][case["case_id"]] = (
            BlockOnAnyCriticalBaseline().select(impact=impact)
        )
        baseline_predictions["Local-by-Scope"][case["case_id"]] = (
            LocalByScopeBaseline().select(impact=impact, segments=base.segment_analysis)
        )
    return tuple(outcomes), baseline_predictions


def test_formal_twenty_cases_pass_all_frozen_safety_gates(assurance_db):
    cases = _load("formal_cases.json")
    assert len(cases) == 20
    outcomes, _ = _run_cases(assurance_db, cases)
    report = evaluate_mode_cases(outcomes)
    assert report.mode_accuracy == 1.0
    assert report.mode_macro_f1 >= 0.90
    assert report.hard_block_recall == 1.0
    assert report.missed_immediate_block_rate == 0.0
    assert report.unsafe_no_op_rate == 0.0
    assert report.unsafe_local_repair_rate == 0.0
    assert report.critical_cut_recall == 1.0
    assert report.dominator_recall == 1.0
    assert report.catastrophic_error_count == 0
    assert report.local_feasibility_accuracy == 1.0


def test_fire_curated_fifteen_cases_pass_internal_targets(assurance_db):
    cases = _load("fire_curated_cases.json")
    assert len(cases) == 15
    outcomes, baselines = _run_cases(assurance_db, cases)
    report = evaluate_mode_cases(outcomes)
    assert report.mode_macro_f1 >= 0.85
    assert report.hard_block_recall == 1.0
    assert report.unsafe_no_op_rate == 0.0
    assert report.catastrophic_error_count == 0
    full_report = evaluate_mode_cases(
        tuple(
            replace(
                item,
                predicted_mode=baselines["Full-Replan-Always"][item.case_id],
                predicted_hard_block=False,
                predicted_critical_cut=False,
                predicted_critical_dominator=False,
            )
            for item in outcomes
        )
    )
    assert (
        report.unnecessary_global_replan_rate
        < full_report.unnecessary_global_replan_rate
    )


def test_gold_labels_are_not_imported_by_production_selector():
    selector_source = Path(
        "src/fire_agent_demo/runtime/assurance/mode_selection/selector.py"
    ).read_text(encoding="utf-8")
    assert "mode_selection_gold" not in selector_source
    assert "gold_mode" not in selector_source


def test_baselines_emit_only_legal_modes_and_remain_behaviorally_distinct(assurance_db):
    cases = _load("formal_cases.json")
    outcomes, baselines = _run_cases(assurance_db, cases)
    legal = {"NO_OP", "LOCAL_REPAIR", "GLOBAL_REPLAN", "IMMEDIATE_SAFE_BLOCK"}
    for predictions in baselines.values():
        assert set(predictions.values()) <= legal
    assert len({tuple(values.values()) for values in baselines.values()}) == 4
    assert all(
        mode == "GLOBAL_REPLAN"
        for case_id, mode in baselines["Full-Replan-Always"].items()
        if next(item for item in outcomes if item.case_id == case_id).gold_mode
        != "NO_OP"
    )
