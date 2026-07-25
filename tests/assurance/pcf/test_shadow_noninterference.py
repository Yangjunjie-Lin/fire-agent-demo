from copy import deepcopy
from types import SimpleNamespace

from fire_agent_demo.runtime.assurance.pcf import (
    AuditLogReference,
    PCFShadowStatus,
    build_pcf_shadow_snapshot,
)
from fire_agent_demo.runtime.assurance.a_cham import AChamEngine

from .conftest import HASH_A, T0
from tests.assurance.a_cham.conftest import (
    compile_method_case,
    runtime_context,
    unrelated_event,
)


def test_shadow_without_fixture_returns_not_compiled_and_does_not_touch_business_result():
    plan = {
        "plan_id": "PLAN", "plan_version_id": "PLAN_V1",
        "completed_step_ids": [],
        "plan_steps": [{"step_id": "S1", "action_id": "A1", "ordinal": 0}],
    }
    graph = SimpleNamespace(graph_id="ACTAH_GRAPH", nodes=(), hyperedges=(), node_map={})
    context = SimpleNamespace(state_snapshot={}, at_time=T0, confirmation_context=None)
    business_result = {
        "selected_mode": "NO_OP", "release_eligibility": True,
        "safety_result": "PASSED", "hitl_result": "CONFIRMED",
        "final_gate_result": "RELEASED", "plan_version": "PLAN_V1",
        "certificate_disposition": "ACTIVE", "llm_call_count": 0,
    }
    before = deepcopy(business_result)
    shadow = build_pcf_shadow_snapshot(
        plan_version=plan,
        actah_graph=graph,
        certificates=(),
        runtime_context=context,
        audit_log_reference=AuditLogReference("AUDIT", HASH_A, 0, 0, "artifact:audit"),
    )
    assert shadow.status is PCFShadowStatus.PCF_NOT_COMPILED, shadow.reason_codes
    assert shadow.pcf is None
    assert business_result == before
    assert shadow.real_world_execution_allowed is False
    assert shadow.allow_persist is False


def test_real_a_cham_no_op_result_is_identical_with_shadow_diagnostics(assurance_db):
    runtime, bundle = compile_method_case(assurance_db)
    context = runtime_context(runtime, bundle)
    args = (
        bundle.initial_bundle.plan_version,
        bundle.actah_graph,
        tuple(bundle.certificates),
        unrelated_event(bundle),
        context,
    )
    off = AChamEngine().transition(*args)
    shadow = build_pcf_shadow_snapshot(
        plan_version=args[0],
        actah_graph=args[1],
        certificates=args[2],
        runtime_context=context,
        audit_log_reference=AuditLogReference(
            "AUDIT_REAL_FIXTURE", HASH_A, 0, 0, "artifact:audit/real-fixture"
        ),
    )
    on = AChamEngine().transition(*args)
    assert shadow.status is PCFShadowStatus.PCF_NOT_COMPILED, shadow.reason_codes
    def business_projection(result):
        return {
            "selected_mode": result.selected_mode,
            "release_eligibility": result.release_eligible,
            "safety_result": tuple(result.invariant_checks),
            "hitl_result": result.reverification_outcome,
            "final_gate_result": result.release_eligible,
            "plan_version": result.plan_version_after.plan_version_id,
            "certificate_disposition": result.certificate_statuses,
            "llm_call_count": 0,
        }

    assert business_projection(off) == business_projection(on)
    assert off.result_hash == on.result_hash
    assert off.selected_mode == on.selected_mode
    assert off.release_eligible == on.release_eligible
    assert off.plan_version_after.plan_version_id == on.plan_version_after.plan_version_id
    assert off.certificate_statuses == on.certificate_statuses
    assert off.invariant_checks == on.invariant_checks
    assert off.reverification_outcome == on.reverification_outcome
