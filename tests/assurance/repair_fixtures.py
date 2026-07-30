from __future__ import annotations

from fire_agent_demo.runtime.assurance.repair.contracts import (
    MARPCandidateAction,
    MARPProblem,
    default_cost_config,
)


NOW = "2026-01-02T03:04:05+00:00"


def make_problem(
    *,
    mode: str = "LOCAL_REPAIR",
    completeness: str = "COMPLETE",
    blocked: tuple[str, ...] = ("ACT_TRAP",),
) -> MARPProblem:
    config = default_cost_config()
    steps = (
        {
            "step_id": "STEP_A",
            "ordinal": 0,
            "action_id": "ACT_A",
            "status": "COMPLETED",
            "predecessor_step_ids": [],
            "dependency_step_ids": [],
        },
        {
            "step_id": "STEP_BAD",
            "ordinal": 1,
            "action_id": "ACT_BAD",
            "status": "PLANNED",
            "predecessor_step_ids": ["STEP_A"],
            "dependency_step_ids": ["STEP_A"],
        },
        {
            "step_id": "STEP_C",
            "ordinal": 2,
            "action_id": "ACT_C",
            "status": "PLANNED",
            "predecessor_step_ids": ["STEP_BAD"],
            "dependency_step_ids": ["STEP_BAD"],
        },
    )

    def action(
        action_id: str,
        *,
        dependencies=(),
        applicability="ALLOWED",
        evidence=(),
        state=(),
        hitl=(),
        risk=0.0,
        cost=5,
    ):
        return MARPCandidateAction(
            action_id=action_id,
            action_type="verification",
            catalog_version="catalog-v1",
            applicability=applicability,
            required_preconditions=(),
            dependencies=tuple(dependencies),
            required_evidence=tuple(evidence),
            required_state=tuple(state),
            required_confirmations=tuple(hitl),
            resource_requirements=(),
            estimated_residual_risk=risk,
            source="fixture_catalog",
            new_action_cost=cost,
        )

    actions = (
        action("ACT_A"),
        action("ACT_BAD", dependencies=("ACT_A",), applicability="DISALLOWED"),
        action(
            "ACT_SAFE",
            dependencies=("ACT_A",),
            evidence=("EVID_SAFE",),
            state=("STATE_SAFE",),
            hitl=("CONFIRM_SAFE",),
            risk=0.1,
            cost=6,
        ),
        action("ACT_TRAP", dependencies=("ACT_A",), cost=0),
        action("ACT_C", dependencies=("ACT_SAFE",)),
    )
    if mode == "LOCAL_REPAIR":
        mutable = ("STEP_BAD",)
        preserved = ("STEP_A", "STEP_C")
    elif mode == "GLOBAL_REPLAN":
        mutable = ("STEP_BAD", "STEP_C")
        preserved = ("STEP_A",)
    else:
        mutable = ()
        preserved = ("STEP_A", "STEP_BAD", "STEP_C")
    return MARPProblem(
        problem_id=f"MARP_FIXTURE_{mode}",
        scene_id="SCENE_FIXTURE",
        incident_id="INCIDENT_FIXTURE",
        original_plan_version_id="PLANV_FIXTURE",
        event_id="EVENT_FIXTURE",
        propagation_run_id="PROP_FIXTURE",
        mode_decision_id="MODE_FIXTURE",
        mode=mode,
        repair_scope=mode,
        original_steps=steps,
        preserved_step_ids=preserved,
        mutable_step_ids=mutable,
        removable_step_ids=mutable,
        candidate_action_ids=tuple(sorted(item.action_id for item in actions)),
        candidate_actions=actions,
        hard_obligations=({"obligation_id": "OBL_SAFE", "hard": True},),
        soft_objectives=(
            {
                "type": "reverification_scope",
                "scope": "ENTIRE_PLAN" if mutable else "NONE",
            },
        ),
        forbidden_action_ids=(),
        blocked_action_ids=blocked,
        mandatory_action_ids=("ACT_A", "ACT_C"),
        ordering_constraints=(
            {"action_id": "ACT_SAFE", "depends_on": ["ACT_A"]},
            {"action_id": "ACT_C", "depends_on": ["ACT_SAFE"]},
        ),
        precondition_constraints=(),
        state_constraints=(),
        evidence_constraints=(),
        confirmation_constraints=(),
        resource_constraints=(),
        mode_scope_constraints=(),
        current_snapshot_id="SNAPSHOT_FIXTURE",
        graph_fingerprint="graph-fixture",
        dependency_compilation_hash="dependency-fixture",
        invalidation_hash="invalidation-fixture",
        mode_decision_hash="mode-fixture",
        cost_config_hash=config.config_hash,
        completeness_status=completeness,
        cost_config=config,
        created_at=NOW,
    )


def action_catalog(problem: MARPProblem) -> tuple[dict, ...]:
    return tuple(
        {
            "action_id": item.action_id,
            "action_type": item.action_type,
            "dependencies": list(item.dependencies),
            "preconditions": [],
            "supporting_rule_ids": [f"RULE_{item.action_id}"],
            "supporting_evidence_chunk_ids": list(item.required_evidence),
            "supporting_state_ids": list(item.required_state),
            "requires_human_confirmation": bool(item.required_confirmations),
            "confirmation_ids": list(item.required_confirmations),
            "critical": True,
            "real_world_execution": False,
        }
        for item in problem.candidate_actions
    )


def proofs(problem: MARPProblem) -> tuple[dict, ...]:
    return tuple(
        {
            "action_id": item.action_id,
            "support_path_id": f"SUPPORT_{item.action_id}",
            "support_status": "verified",
            "support_score": 1.0,
            "rule_supports": [],
            "evidence_supports": [],
            "state_supports": [],
            "incident_fact_supports": [],
            "precondition_checks": [],
            "contradiction_checks": [],
            "stale_state_ids": [],
            "conflicting_state_ids": [],
        }
        for item in problem.candidate_actions
    )


__all__ = ["NOW", "action_catalog", "make_problem", "proofs"]
