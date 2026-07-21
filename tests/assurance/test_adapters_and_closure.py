from __future__ import annotations

import ast
import inspect

import fire_agent_demo.runtime.assurance.adapters.existing_results as adapter_module
from fire_agent_demo.runtime.assurance.contracts import (
    ASSURANCE_EVENT_SCHEMA_VERSION,
    AssuranceEvent,
)

from fire_agent_demo.runtime.assurance.adapters import (
    build_assurance_certificate_from_existing_verification,
    build_certificate_dependencies,
    build_plan_dependencies_from_existing_result,
    build_plan_version_from_existing_result,
    build_state_delta,
    build_state_event,
    build_state_snapshot_from_current_state,
)
from fire_agent_demo.runtime.assurance.storage import (
    AssuranceCertificateRepository,
    AssuranceEventRepository,
    CertificateDependencyRepository,
    PlanDependencyRepository,
    PlanVersionRepository,
    StateDeltaRepository,
    StateEventRepository,
    StateSnapshotRepository,
)


def test_offline_plan_and_state_persistence_closures(assurance_db):
    snapshots = StateSnapshotRepository(assurance_db)
    deltas = StateDeltaRepository(assurance_db)
    events = StateEventRepository(assurance_db)
    plans = PlanVersionRepository(assurance_db)
    dependencies = PlanDependencyRepository(assurance_db)
    certificates = AssuranceCertificateRepository(assurance_db)
    certificate_dependencies = CertificateDependencyRepository(assurance_db)
    assurance_events = AssuranceEventRepository(assurance_db)
    s1 = build_state_snapshot_from_current_state(
        {"equipment": {"E1": {"status": "ok", "confidence": 1.0}}},
        scene_id="scene",
        incident_id="incident",
        snapshot_version=1,
        captured_at="2026-01-01T00:00:00Z",
        source_versions={"E1": "v1"},
        freshness_summary={"E1": "fresh"},
    )
    s2 = build_state_snapshot_from_current_state(
        {
            "equipment": {
                "E1": {"status": "warn", "confidence": 0.5},
                "E2": {"status": "ok"},
            }
        },
        scene_id="scene",
        incident_id="incident",
        snapshot_version=2,
        captured_at="2026-01-01T00:01:00Z",
        source_versions={"E1": "v2"},
        freshness_summary={"E1": "stale"},
    )
    snapshots.create(s1)
    snapshots.create(s2)
    delta = build_state_delta(
        s1, s2, trigger_event_ids=["EV1"], detected_at="2026-01-01T00:01:00Z"
    )
    deltas.create(delta)
    assert "source_versions.E1" in delta.changed_fields["__snapshot__"]
    assert "freshness_summary.E1" in delta.changed_fields["__snapshot__"]
    assurance_db.execute(
        "INSERT INTO dynamic_entities(entity_id,entity_type,label,created_at) VALUES ('E1','equipment','Fixture equipment','2026-01-01T00:00:00+00:00')"
    )
    event = build_state_event(
        event_id="EV1",
        scene_id="scene",
        incident_id="incident",
        entity_id="E1",
        event_type="state_update",
        previous_state={"status": "ok", "confidence": 1.0},
        new_state={"status": "warn", "confidence": 0.5, "freshness": "fresh"},
        observed_at="2026-01-01T00:01:00Z",
        received_at="2026-01-01T00:01:00Z",
        source="test",
        confidence=1.0,
        source_version="fixture",
        related_snapshot_id=s2.snapshot_id,
    )
    events.create(event)
    existing = {
        "escp_result": {
            "selected_plan_id": "P1",
            "candidate_plans": [{"plan_id": "P1", "ordered_action_ids": ["A1"]}],
            "selected_actions": [
                {
                    "action_id": "A1",
                    "supporting_rule_ids": ["RULE_1"],
                    "preconditions": ["PRE_1", "PRE_1"],
                }
            ],
            "verification_result": {"plan_valid": True},
        }
    }
    plan = build_plan_version_from_existing_result(
        existing,
        scene_id="scene",
        incident_id="incident",
        based_on_snapshot_id=s2.snapshot_id,
        created_at="2026-01-01T00:02:00Z",
    )
    plans.create(plan)
    deps = build_plan_dependencies_from_existing_result(
        plan, existing, created_at="2026-01-01T00:02:00Z"
    )
    assert {item.action_id for item in deps} == {"A1"}
    assert {item.dependency_source_id for item in deps} == {"RULE_1", "PRE_1"}
    for item in deps:
        dependencies.create(item)
    certificate = build_assurance_certificate_from_existing_verification(
        plan, {"plan_valid": True}, dependencies=deps, valid_from="2026-01-01T00:02:00Z"
    )
    certificates.create(certificate)
    for item in build_certificate_dependencies(
        certificate, deps, created_at="2026-01-01T00:02:00Z"
    ):
        certificate_dependencies.create(item)
    lifecycle = AssuranceEvent(
        assurance_event_id="AE1",
        scene_id="scene",
        incident_id="incident",
        plan_id=plan.plan_id,
        plan_version_id=plan.plan_version_id,
        certificate_id=certificate.certificate_id,
        dependency_id=None,
        event_type="CERTIFICATE_ISSUED",
        event_payload={"certificate_hash": certificate.certificate_hash},
        triggered_by="offline_fixture",
        occurred_at="2026-01-01T00:02:00+00:00",
        schema_version=ASSURANCE_EVENT_SCHEMA_VERSION,
        created_at="2026-01-01T00:02:00+00:00",
        updated_at="2026-01-01T00:02:00+00:00",
        source="test",
        provenance={},
        metadata={},
    )
    assurance_events.create(lifecycle)
    assurance_db.commit()
    assert snapshots.get(s1.snapshot_id).snapshot_hash == s1.snapshot_hash
    assert deltas.get(delta.delta_id).delta_hash == delta.delta_hash
    assert events.get("EV1").event_id == "EV1"
    assert plans.get(plan.plan_version_id).plan_hash == plan.plan_hash
    assert len(dependencies.list_by_plan_version(plan.plan_version_id)) == len(deps)
    restored_certificate = certificates.get(certificate.certificate_id)
    assert restored_certificate.certificate_hash == certificate.certificate_hash
    assert len(
        certificate_dependencies.list_by_certificate(certificate.certificate_id)
    ) == len(deps)
    assert assurance_events.get("AE1") == lifecycle
    assert events.list_by_scene("scene", "incident") == [event]
    assert plan.real_world_execution_allowed is False
    assert certificate.real_world_execution_allowed is False


def test_adapter_is_conservative_and_has_no_model_transport():
    existing = {
        "selected_plan_id": "P1",
        "candidate_plans": [{"plan_id": "P1", "ordered_action_ids": ["CATALOG_A1"]}],
    }
    first = build_plan_version_from_existing_result(
        existing, scene_id="s", incident_id="i", created_at="2026-01-01T00:00:00Z"
    )
    second = build_plan_version_from_existing_result(
        {
            "candidate_plans": [
                {"ordered_action_ids": ["CATALOG_A1"], "plan_id": "P1"}
            ],
            "selected_plan_id": "P1",
        },
        scene_id="s",
        incident_id="i",
        created_at="2026-01-01T00:00:00Z",
    )
    assert first.plan_hash == second.plan_hash
    assert [step["action_id"] for step in first.plan_steps] == ["CATALOG_A1"]
    assert (
        build_plan_dependencies_from_existing_result(
            first, existing, created_at="2026-01-01T00:00:00Z"
        )
        == []
    )
    incomplete = build_assurance_certificate_from_existing_verification(
        first, {}, valid_from="2026-01-01T00:00:00Z", release_eligibility="ELIGIBLE"
    )
    assert incomplete.verification_status == "INCOMPLETE"
    assert incomplete.release_eligibility == "NOT_ELIGIBLE"
    tree = ast.parse(inspect.getsource(adapter_module))
    imports = {
        node.names[0].name for node in ast.walk(tree) if isinstance(node, ast.Import)
    } | {
        str(node.module or "")
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
    }
    assert not any(name == "openai" or ".llm" in name for name in imports)
