"""Run the deterministic Prompt 6 -> Prompt 7 -> Prompt 8 offline closure."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from fire_agent_demo.runtime.assurance.dependency import DependencyCompilationService
from fire_agent_demo.runtime.assurance.invalidation import InvalidationService
from fire_agent_demo.runtime.assurance.invalidation.contracts import (
    InvalidationPropagationResult,
)
from fire_agent_demo.runtime.assurance.mode_selection import (
    AssuranceModeAnalysisPipeline,
    ModeSelectionService,
)
from fire_agent_demo.runtime.assurance.repair import (
    MARPConstraintCompiler,
    MARPProblemCompiler,
    MARPRepairService,
    RepairPersistenceService,
    RepairVerificationContext,
    compare_methods,
)
from fire_agent_demo.runtime.assurance.storage import connect_assurance_database
from scripts.a_cham.compile_initial_assurance import FIXED_TIME, _fixture
from scripts.a_cham.run_invalidation import EVENT_TIME, _default_event


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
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
        propagation = (
            invalidation.propagation
            or InvalidationPropagationResult.from_dict(
                invalidation.run_record.result_payload,
                graph_after=invalidation.graph_after,
            )
        )
        mode_result = ModeSelectionService(
            connection, clock=lambda: EVENT_TIME
        ).analyze_and_persist(
            propagation_result=propagation,
            graph=invalidation.graph_after,
            plan_version=bundle.initial_bundle.plan_version,
        )
        analysis = mode_result.analysis or AssuranceModeAnalysisPipeline().analyze(
            propagation_result=propagation,
            graph=invalidation.graph_after,
            plan_version=bundle.initial_bundle.plan_version,
            at_time=EVENT_TIME,
        )
        normalized = bundle.initial_bundle.normalized_result
        problem = MARPProblemCompiler().compile(
            mode_decision=analysis.decision,
            invalidation_result=propagation,
            original_plan=bundle.initial_bundle.plan_version,
            action_catalog=normalized.action_catalog,
            current_snapshot=bundle.initial_bundle.state_snapshot,
            dependency_compilation_hash=bundle.compilation.compilation_hash,
            mandatory_action_ids=normalized.mandatory_actions,
            forbidden_action_ids=normalized.forbidden_actions,
            blocked_action_ids=normalized.blocked_actions,
            created_at=EVENT_TIME,
        )
        context = RepairVerificationContext(
            scene_id=problem.scene_id,
            incident_id=problem.incident_id,
            plan_id=bundle.initial_bundle.plan_version.plan_id,
            action_catalog=tuple(normalized.action_catalog),
            evidence_registry=runtime.get("evidence_registry", {}),
            incident={},
            risk_assessment={},
            decision_envelope=runtime["agent_output"]["decision_envelope"],
            canonical_input={},
            routing_plan={},
            proof_records=tuple(normalized.action_supports),
            resource_bundle_version=normalized.resource_bundle_version or "unknown",
            policy_bundle_version=normalized.policy_bundle_version or "unknown",
            verifier_versions=normalized.verifier_versions,
            clock=lambda: EVENT_TIME,
        )
        execution = MARPRepairService(
            persistence_service=RepairPersistenceService(connection)
        ).repair(
            problem=problem,
            original_plan=bundle.initial_bundle.plan_version,
            context=context,
            state_snapshot=bundle.initial_bundle.state_snapshot,
            old_certificates=bundle.certificates,
            graph=invalidation.graph_after,
        )
        exact = execution.result.exact_solution
        scalable = execution.result.scalable_solution
        comparisons = compare_methods(problem)
        compiled_constraints = MARPConstraintCompiler().compile(problem)
        summary = {
            "repair_run_id": execution.result.repair_run_id,
            "problem_id": problem.problem_id,
            "mode": problem.mode,
            "original_plan_version_id": problem.original_plan_version_id,
            "new_plan_version_id": execution.result.new_plan_version_id,
            "problem_size": len(problem.original_steps),
            "mutable_step_count": len(problem.mutable_step_ids),
            "mutable_step_ids": list(problem.mutable_step_ids),
            "preserved_scope_step_ids": list(problem.preserved_step_ids),
            "candidate_action_count": len(problem.candidate_action_ids),
            "hard_constraint_count": compiled_constraints.hard_constraint_count,
            "hard_obligation_count": len(problem.hard_obligations),
            "soft_objective_count": len(problem.soft_objectives),
            "problem_hash": problem.problem_hash,
            "cost_config_hash": problem.cost_config_hash,
            "exact_status": exact.status if exact else "NOT_RUN",
            "exact_objective": exact.objective_value if exact else None,
            "exact_solution_hash": exact.solution_hash if exact else None,
            "exact_solver_statistics": exact.solver_statistics if exact else {},
            "scalable_status": scalable.status if scalable else "NOT_RUN",
            "scalable_objective": scalable.objective_value if scalable else None,
            "scalable_solution_hash": scalable.solution_hash if scalable else None,
            "scalable_solver_statistics": scalable.solver_statistics
            if scalable
            else {},
            "optimality_gap": 0.0
            if exact and scalable and exact.status == scalable.status == "BLOCK_ONLY"
            else None,
            "preserved_steps": list(
                (scalable or exact).preserved_step_ids if scalable or exact else ()
            ),
            "removed_steps": list(
                (scalable or exact).removed_step_ids if scalable or exact else ()
            ),
            "added_steps": list(
                (scalable or exact).added_steps if scalable or exact else ()
            ),
            "replaced_steps": list(
                (scalable or exact).replaced_steps if scalable or exact else ()
            ),
            "evidence_acquisitions": list(
                (scalable or exact).required_evidence_acquisitions
                if scalable or exact
                else ()
            ),
            "state_refreshes": list(
                (scalable or exact).required_state_refreshes
                if scalable or exact
                else ()
            ),
            "required_hitl": list(
                (scalable or exact).required_hitl if scalable or exact else ()
            ),
            "estimated_reverification_scope": (
                scalable or exact
            ).required_reverification_scope
            if scalable or exact
            else "NONE",
            "escp_status": execution.result.escp_status,
            "safety_status": execution.result.safety_status,
            "hitl_status": execution.result.hitl_status,
            "final_gate_status": execution.result.final_gate_status,
            "repair_status": execution.result.status,
            "new_actah_fingerprint": execution.result.new_actah_fingerprint,
            "new_certificate_ids": list(execution.result.new_certificate_ids),
            "release_eligibility": execution.result.release_eligibility,
            "latency_ms": execution.result.latency_ms,
            "fallback_used": execution.result.fallback_used,
            "solution_hash": execution.result.solution_hash,
            "baseline_comparison": [item.to_dict() for item in comparisons],
            "real_world_execution_allowed": False,
            "allow_persist": False,
            "no_paid_api": True,
            "selective_reverification_used": False,
        }
        summary["gate_passed"] = bool(
            summary["mode"] == "IMMEDIATE_SAFE_BLOCK"
            and summary["repair_status"] == "BLOCK_ONLY"
            and summary["exact_status"] == "BLOCK_ONLY"
            and summary["scalable_status"] == "BLOCK_ONLY"
            and summary["new_plan_version_id"] is None
            and summary["release_eligibility"] is False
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
