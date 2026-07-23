"""Run the deterministic Prompt 6 invalidation closure completely offline."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from fire_agent_demo.runtime.assurance.dependency import DependencyCompilationService
from fire_agent_demo.runtime.assurance.invalidation import (
    ENGINE_VERSION,
    AssuranceChangeEvent,
    InvalidationConfig,
    InvalidationPropagationEngine,
    InvalidationService,
    aggregate_metrics,
    build_change_event,
    compare_incremental_to_full,
    persist_counterexample,
    run_full_assurance_reverification,
)
from fire_agent_demo.runtime.assurance.storage import connect_assurance_database

from scripts.a_cham.compile_initial_assurance import _fixture


FIXED_TIME = "2026-01-02T03:04:05+00:00"
EVENT_TIME = "2026-01-02T03:04:06+00:00"


def _default_event(bundle) -> AssuranceChangeEvent:
    dependency = next(
        item
        for item in bundle.compilation.compiled_dependencies
        if item.dependency_type == "RULE"
    )
    plan = bundle.initial_bundle.plan_version
    return build_change_event(
        event_type="RULE_SUPERSEDED",
        scene_id=plan.scene_id,
        incident_id=plan.incident_id,
        plan_id=plan.plan_id,
        plan_version_id=plan.plan_version_id,
        subject_type="RULE",
        subject_id=dependency.dependency_source_id,
        subject_version_before=dependency.source_version,
        subject_version_after=f"{dependency.source_version or 'rule'}-superseded",
        previous_status=dependency.current_status,
        new_status="INVALID",
        snapshot_id_before=dependency.snapshot_id,
        snapshot_id_after=dependency.snapshot_id,
        observed_at=EVENT_TIME,
        received_at=EVENT_TIME,
        effective_at=EVENT_TIME,
        source="offline_rule_registry",
        authority_level="RULE_AUTHORITY",
        payload={"reason": "deterministic_offline_supersession"},
        provenance={"fixture": "scripts.a_cham.compile_initial_assurance"},
    )


def _summary_payload(propagation, graph_after, differential, metrics, persisted):
    result = propagation.to_dict()
    node_count = len(graph_after.nodes)
    edge_count = len(graph_after.hyperedges)
    return {
        "propagation_run_id": result["propagation_run_id"],
        "event_id": result["event"]["event_id"],
        "event_type": result["event"]["event_type"],
        "plan_version_id": result["event"]["plan_version_id"],
        "graph_fingerprint_before": result["graph_fingerprint_before"],
        "graph_fingerprint_after": result["graph_fingerprint_after"],
        "direct_invalidations": result["invalidated_dependency_ids"],
        "invalidated_logical_groups": result["invalidated_logical_group_ids"],
        "invalidated_obligations": result["invalidated_obligation_ids"],
        "affected_actions": result["affected_action_ids"],
        "affected_plan_steps": result["affected_plan_step_ids"],
        "downstream_steps": result["affected_downstream_step_ids"],
        "unaffected_steps": result["unaffected_plan_step_ids"],
        "completed_steps": result["completed_plan_step_ids"],
        "currently_executing_steps": result["currently_executing_plan_step_ids"],
        "future_steps": result["future_plan_step_ids"],
        "revoked_certificates": result["revoked_certificate_ids"],
        "preservable_certificates": result["preservable_certificate_ids"],
        "recheck_required_certificates": result["recheck_required_certificate_ids"],
        "hard_block_detected": result["hard_block_detected"],
        "critical_assurance_lost": result["critical_assurance_lost"],
        "release_before": result["plan_release_eligibility_before"],
        "release_after": result["plan_release_eligibility_after"],
        "dependency_completeness_assumption_satisfied": result[
            "dependency_completeness_assumption_satisfied"
        ],
        "incremental_full_agreement": differential.incremental_full_agreement,
        "critical_verdict_mismatch_count": differential.critical_verdict_mismatch_count,
        "unsafe_preservation_count": len(differential.unsafe_preservation_ids),
        "stale_certificate_survival_count": len(
            differential.stale_certificate_survival_ids
        ),
        "graph_node_count": node_count,
        "graph_edge_count": edge_count,
        "affected_node_count": len(result["visited_node_ids"]),
        "affected_edge_count": len(result["visited_edge_ids"]),
        "visited_node_ratio": len(result["visited_node_ids"]) / max(1, node_count),
        "visited_edge_ratio": len(result["visited_edge_ids"]) / max(1, edge_count),
        "latency_ms": result["latency_ms"],
        "propagation_hash": result["propagation_hash"],
        "metrics": metrics.to_dict(),
        "persistence": {
            "already_exists": persisted.already_exists,
            "dry_run": persisted.dry_run,
            "run_record_round_trip": (
                persisted.run_record.propagation_hash == result["propagation_hash"]
            ),
            "assurance_event_count": len(persisted.assurance_events),
        },
        "engine_version": ENGINE_VERSION,
        "real_world_execution_allowed": False,
        "allow_persist": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--event", type=Path, help="optional AssuranceChangeEvent JSON")
    parser.add_argument(
        "--counterexamples",
        type=Path,
        default=Path("tests/fixtures/a_cham/invalidation_counterexamples"),
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    runtime, state = _fixture()
    connection = connect_assurance_database(args.db)
    try:
        bundle = DependencyCompilationService(
            connection, clock=lambda: FIXED_TIME
        ).compile_and_persist(runtime, state_input=state)
        event = (
            AssuranceChangeEvent.from_json(args.event.read_text(encoding="utf-8"))
            if args.event
            else _default_event(bundle)
        )
        config = InvalidationConfig()
        incremental = InvalidationPropagationEngine(config).propagate(
            event=event,
            graph=bundle.actah_graph,
            plan_version=bundle.initial_bundle.plan_version,
            dependencies=bundle.compilation.compiled_dependencies,
            certificates=bundle.certificates,
            certificate_dependencies=bundle.certificate_dependencies,
            completeness_report=bundle.compilation.completeness_report,
            at_time=EVENT_TIME,
        )
        full = run_full_assurance_reverification(
            event=event,
            graph=bundle.actah_graph,
            plan_version=bundle.initial_bundle.plan_version,
            dependencies=bundle.compilation.compiled_dependencies,
            certificates=bundle.certificates,
            certificate_dependencies=bundle.certificate_dependencies,
            completeness_report=bundle.compilation.completeness_report,
            at_time=EVENT_TIME,
        )
        differential = compare_incremental_to_full(incremental, full)
        metrics = aggregate_metrics((incremental,), (differential,))
        counterexample = persist_counterexample(
            args.counterexamples,
            incremental=incremental,
            full=full,
            differential=differential,
            graph_before=bundle.actah_graph,
            plan_version=bundle.initial_bundle.plan_version,
            certificates=bundle.certificates,
            engine_version=config.engine_version,
            config_hash=config.config_hash(),
        )
        persisted = InvalidationService(
            connection, clock=lambda: EVENT_TIME, config=config
        ).propagate_and_persist(
            event=event,
            graph=bundle.actah_graph,
            plan_version=bundle.initial_bundle.plan_version,
            dependencies=bundle.compilation.compiled_dependencies,
            certificates=bundle.certificates,
            certificate_dependencies=bundle.certificate_dependencies,
            completeness_report=bundle.compilation.completeness_report,
            dependency_compilation_hash=bundle.compilation.compilation_hash,
            dry_run=args.dry_run,
        )
        summary = _summary_payload(
            incremental, persisted.graph_after, differential, metrics, persisted
        )
        summary["counterexample"] = str(counterexample) if counterexample else None
        summary["gate_passed"] = bool(
            differential.incremental_full_agreement
            and not differential.unsafe_preservation_ids
            and not differential.stale_certificate_survival_ids
            and differential.critical_verdict_mismatch_count == 0
            and metrics.critical_invalidation_recall == 1.0
            and metrics.hard_block_invalidation_recall == 1.0
            and summary["persistence"]["run_record_round_trip"]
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
