"""Run the complete deterministic Prompt 6 -> Prompt 7 offline closure."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import median
from time import perf_counter

from fire_agent_demo.runtime.assurance.dependency import DependencyCompilationService
from fire_agent_demo.runtime.assurance.invalidation import InvalidationService
from fire_agent_demo.runtime.assurance.invalidation.contracts import (
    InvalidationPropagationResult,
)
from fire_agent_demo.runtime.assurance.mode_selection import (
    AssuranceModeAnalysisPipeline,
    ModeSelectionService,
)
from fire_agent_demo.runtime.assurance.storage import connect_assurance_database
from scripts.a_cham.compile_initial_assurance import FIXED_TIME, _fixture
from scripts.a_cham.mode_selection_evaluation import (
    evaluate_gold_cases,
    load_gold_cases,
)
from scripts.a_cham.run_invalidation import EVENT_TIME, _default_event


def _gate(report, *, formal: bool) -> bool:
    return bool(
        report.hard_block_recall == 1.0
        and report.missed_immediate_block_rate == 0.0
        and report.unsafe_no_op_rate == 0.0
        and report.unsafe_local_repair_rate == 0.0
        and report.critical_cut_recall == 1.0
        and report.dominator_recall == 1.0
        and report.catastrophic_error_count == 0
        and report.mode_macro_f1 >= (0.90 if formal else 0.85)
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument(
        "--formal-gold",
        type=Path,
        default=Path("tests/fixtures/a_cham/mode_selection_gold/formal_cases.json"),
    )
    parser.add_argument(
        "--fire-gold",
        type=Path,
        default=Path(
            "tests/fixtures/a_cham/mode_selection_gold/fire_curated_cases.json"
        ),
    )
    parser.add_argument("--replays", type=int, default=20)
    args = parser.parse_args(argv)
    if args.replays < 2:
        parser.error("--replays must be at least 2")

    runtime, state = _fixture()
    connection = connect_assurance_database(args.db)
    try:
        bundle = DependencyCompilationService(
            connection, clock=lambda: FIXED_TIME
        ).compile_and_persist(runtime, state_input=state)
        event = _default_event(bundle)
        invalidation = InvalidationService(
            connection, clock=lambda: EVENT_TIME
        ).propagate_and_persist(
            event=event,
            graph=bundle.actah_graph,
            plan_version=bundle.initial_bundle.plan_version,
            dependencies=bundle.compilation.compiled_dependencies,
            certificates=bundle.certificates,
            certificate_dependencies=bundle.certificate_dependencies,
            completeness_report=bundle.compilation.completeness_report,
            dependency_compilation_hash=bundle.compilation.compilation_hash,
        )
        propagation = invalidation.propagation
        if propagation is None:
            propagation = InvalidationPropagationResult.from_dict(
                invalidation.run_record.result_payload,
                graph_after=invalidation.graph_after,
            )
        mode_service = ModeSelectionService(connection, clock=lambda: EVENT_TIME)
        persisted = mode_service.analyze_and_persist(
            propagation_result=propagation,
            graph=invalidation.graph_after,
            plan_version=bundle.initial_bundle.plan_version,
        )
        retry = mode_service.analyze_and_persist(
            propagation_result=propagation,
            graph=invalidation.graph_after,
            plan_version=bundle.initial_bundle.plan_version,
        )
        analysis = persisted.analysis
        if analysis is None:
            analysis = AssuranceModeAnalysisPipeline().analyze(
                propagation_result=propagation,
                graph=invalidation.graph_after,
                plan_version=bundle.initial_bundle.plan_version,
                at_time=EVENT_TIME,
            )

        replay_hashes: set[str] = set()
        latencies: list[float] = []
        for _ in range(args.replays):
            started = perf_counter()
            replay = AssuranceModeAnalysisPipeline().analyze(
                propagation_result=propagation,
                graph=invalidation.graph_after,
                plan_version=bundle.initial_bundle.plan_version,
                at_time=EVENT_TIME,
            )
            latencies.append((perf_counter() - started) * 1000)
            replay_hashes.add(replay.decision.decision_hash)

        formal, formal_baselines, _ = evaluate_gold_cases(
            connection, load_gold_cases(args.formal_gold)
        )
        fire, fire_baselines, _ = evaluate_gold_cases(
            connection, load_gold_cases(args.fire_gold)
        )
        sorted_latency = sorted(latencies)
        p95_index = min(
            len(sorted_latency) - 1,
            max(0, int(len(sorted_latency) * 0.95 + 0.999999) - 1),
        )
        decision = analysis.decision
        summary = {
            "decision_id": decision.decision_id,
            "event_id": decision.event_id,
            "plan_version_id": decision.plan_version_id,
            "selected_mode": decision.selected_mode,
            "decision_status": decision.decision_status,
            "hard_block_detected": analysis.impact_features.hard_block_detected,
            "critical_cut_hit": bool(analysis.cut_analysis.critical_cut_hits),
            "critical_dominator_hit": bool(
                analysis.dominator_analysis.invalidated_critical_dominator_ids
            ),
            "local_repair_feasible": analysis.local_feasibility.feasible,
            "global_assumption_failure_count": len(
                analysis.global_assumptions.failed_assumption_ids
            ),
            "affected_segment_count": len(analysis.segment_analysis.segments),
            "reason_codes": list(decision.reason_codes),
            "gold_mode": "IMMEDIATE_SAFE_BLOCK",
            "mode_correct": decision.selected_mode == "IMMEDIATE_SAFE_BLOCK",
            "catastrophic_error_count": formal.catastrophic_error_count
            + fire.catastrophic_error_count,
            "selector_version": decision.selector_version,
            "decision_hash": decision.decision_hash,
            "latency_ms": {
                "median": median(latencies),
                "p95": sorted_latency[p95_index],
                "replays": args.replays,
            },
            "analysis": {
                "graph_nodes": len(invalidation.graph_after.nodes),
                "graph_edges": len(invalidation.graph_after.hyperedges),
                "target_subgraph_size": analysis.cut_analysis.target_subgraph_size,
                "targets_analyzed": len(analysis.cut_analysis.targets),
                "minimal_cut_count": analysis.cut_analysis.cut_enumeration_count,
                "critical_cut_hit_count": len(analysis.cut_analysis.critical_cut_hits),
                "partially_hit_cut_count": len(
                    analysis.cut_analysis.partially_hit_cut_sets
                ),
                "cut_analysis_complete": analysis.cut_analysis.analysis_complete,
                "cut_latency_ms": analysis.cut_analysis.latency_ms,
                "dominator_count": sum(
                    len(item.dominator_ids)
                    for item in analysis.dominator_analysis.targets
                ),
                "critical_dominator_count": sum(
                    len(item.critical_dominator_ids)
                    for item in analysis.dominator_analysis.targets
                ),
                "invalidated_critical_dominator_count": len(
                    analysis.dominator_analysis.invalidated_critical_dominator_ids
                ),
                "dominator_traversal_count": analysis.dominator_analysis.traversal_count,
                "dominator_analysis_complete": analysis.dominator_analysis.analysis_complete,
                "dominator_latency_ms": analysis.dominator_analysis.latency_ms,
            },
            "local_feasibility": analysis.local_feasibility.to_dict(),
            "formal_evaluation": formal.to_dict(),
            "fire_evaluation": fire.to_dict(),
            "formal_baselines": {
                key: value.to_dict() for key, value in formal_baselines.items()
            },
            "fire_baselines": {
                key: value.to_dict() for key, value in fire_baselines.items()
            },
            "persistence": {
                "first_already_exists": persisted.already_exists,
                "retry_already_exists": retry.already_exists,
                "decision_round_trip": retry.decision.decision_hash
                == decision.decision_hash,
            },
            "decision_determinism": len(replay_hashes) == 1,
            "formal_gate_passed": _gate(formal, formal=True),
            "fire_gate_passed": _gate(fire, formal=False),
            "real_world_execution_allowed": False,
            "allow_persist": False,
            "no_paid_api": True,
        }
        summary["gate_passed"] = bool(
            summary["formal_gate_passed"]
            and summary["fire_gate_passed"]
            and summary["decision_determinism"]
            and summary["mode_correct"]
            and summary["persistence"]["decision_round_trip"]
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True))
        return 0 if summary["gate_passed"] else 1
    finally:
        connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
