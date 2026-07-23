from __future__ import annotations

import json

import pytest

from fire_agent_demo.runtime.assurance.invalidation import InvalidationService
from fire_agent_demo.runtime.assurance.mode_selection import (
    ModeSelectionPersistenceError,
    ModeSelectionService,
    persist_mode_counterexample,
)
from fire_agent_demo.runtime.assurance.mode_selection.contracts import (
    AssuranceModeDecision,
)
from fire_agent_demo.runtime.assurance.storage import (
    ModeDecisionRepository,
    ModeSelectionRunRepository,
)
from scripts.a_cham.run_invalidation import EVENT_TIME, _default_event
from tests.assurance.mode_selection_fixtures import compile_prompt7_bundle


def _persist_propagation(connection, bundle):
    return InvalidationService(
        connection, clock=lambda: EVENT_TIME
    ).propagate_and_persist(
        event=_default_event(bundle),
        graph=bundle.actah_graph,
        plan_version=bundle.initial_bundle.plan_version,
        dependencies=bundle.compilation.compiled_dependencies,
        certificates=bundle.certificates,
        certificate_dependencies=bundle.certificate_dependencies,
        completeness_report=bundle.compilation.completeness_report,
        dependency_compilation_hash=bundle.compilation.compilation_hash,
    )


def test_successful_mode_decision_persists_trace_and_retries_idempotently(assurance_db):
    bundle, _, _ = compile_prompt7_bundle(assurance_db)
    invalidation = _persist_propagation(assurance_db, bundle)
    service = ModeSelectionService(assurance_db, clock=lambda: EVENT_TIME)
    first = service.analyze_and_persist(
        propagation_result=invalidation.propagation,
        graph=invalidation.graph_after,
        plan_version=bundle.initial_bundle.plan_version,
    )
    second = service.analyze_and_persist(
        propagation_result=invalidation.propagation,
        graph=invalidation.graph_after,
        plan_version=bundle.initial_bundle.plan_version,
    )
    assert first.decision.selected_mode == "IMMEDIATE_SAFE_BLOCK"
    assert not first.already_exists
    assert second.already_exists
    assert second.decision.decision_hash == first.decision.decision_hash
    assert (
        ModeSelectionRunRepository(assurance_db).get(
            first.run_record.mode_selection_run_id
        )
        == first.run_record
    )
    assert (
        ModeDecisionRepository(assurance_db).get(first.decision.decision_id)
        == first.decision
    )
    assert len(first.assurance_events) == 6
    assert (
        assurance_db.execute("SELECT COUNT(*) FROM mode_selection_runs").fetchone()[0]
        == 1
    )
    assert (
        assurance_db.execute("SELECT COUNT(*) FROM mode_decisions").fetchone()[0] == 1
    )


def test_mode_selection_dry_run_writes_nothing(assurance_db):
    bundle, _, _ = compile_prompt7_bundle(assurance_db)
    invalidation = _persist_propagation(assurance_db, bundle)
    result = ModeSelectionService(
        assurance_db, clock=lambda: EVENT_TIME
    ).analyze_and_persist(
        propagation_result=invalidation.propagation,
        graph=invalidation.graph_after,
        plan_version=bundle.initial_bundle.plan_version,
        dry_run=True,
    )
    assert result.dry_run
    assert (
        assurance_db.execute("SELECT COUNT(*) FROM mode_selection_runs").fetchone()[0]
        == 0
    )
    assert (
        assurance_db.execute("SELECT COUNT(*) FROM mode_decisions").fetchone()[0] == 0
    )


@pytest.mark.parametrize("checkpoint", ["run", "decision", "events"])
def test_mode_selection_write_failure_rolls_back_every_record(assurance_db, checkpoint):
    bundle, _, _ = compile_prompt7_bundle(assurance_db)
    invalidation = _persist_propagation(assurance_db, bundle)

    def fail(name: str) -> None:
        if name == checkpoint:
            raise RuntimeError("injected mode persistence failure")

    with pytest.raises(ModeSelectionPersistenceError):
        ModeSelectionService(
            assurance_db, clock=lambda: EVENT_TIME, failure_hook=fail
        ).analyze_and_persist(
            propagation_result=invalidation.propagation,
            graph=invalidation.graph_after,
            plan_version=bundle.initial_bundle.plan_version,
        )
    assert (
        assurance_db.execute("SELECT COUNT(*) FROM mode_selection_runs").fetchone()[0]
        == 0
    )
    assert (
        assurance_db.execute("SELECT COUNT(*) FROM mode_decisions").fetchone()[0] == 0
    )
    assert (
        assurance_db.execute(
            "SELECT COUNT(*) FROM assurance_events WHERE event_type LIKE 'MODE_%' OR event_type LIKE '%ANALYSIS_COMPLETED'"
        ).fetchone()[0]
        == 0
    )


def test_mode_history_is_immutable(assurance_db):
    bundle, _, _ = compile_prompt7_bundle(assurance_db)
    invalidation = _persist_propagation(assurance_db, bundle)
    result = ModeSelectionService(
        assurance_db, clock=lambda: EVENT_TIME
    ).analyze_and_persist(
        propagation_result=invalidation.propagation,
        graph=invalidation.graph_after,
        plan_version=bundle.initial_bundle.plan_version,
    )
    with pytest.raises(Exception, match="immutable"):
        assurance_db.execute(
            "UPDATE mode_decisions SET selected_mode='NO_OP' WHERE decision_id=?",
            (result.decision.decision_id,),
        )
    assurance_db.rollback()
    with pytest.raises(Exception, match="immutable"):
        assurance_db.execute(
            "DELETE FROM mode_selection_runs WHERE mode_selection_run_id=?",
            (result.run_record.mode_selection_run_id,),
        )
    assurance_db.rollback()


def test_corrupted_nested_analysis_hash_is_rejected(assurance_db):
    _, _, analysis = compile_prompt7_bundle(assurance_db)
    payload = analysis.decision.to_dict()
    payload["local_repair_feasibility"]["analysis_hash"] = "corrupted"
    with pytest.raises(Exception, match="analysis_hash mismatch"):
        AssuranceModeDecision.from_dict(payload)


def test_counterexample_contains_complete_replay_payload(assurance_db, tmp_path):
    bundle, propagation, analysis = compile_prompt7_bundle(assurance_db)
    target = persist_mode_counterexample(
        tmp_path,
        graph=propagation.graph_after,
        plan_version=bundle.initial_bundle.plan_version,
        propagation=propagation,
        analysis=analysis,
        gold_mode="NO_OP",
        difference={"selected_mode": ["NO_OP", analysis.decision.selected_mode]},
        selector_version=analysis.decision.selector_version,
        config_hash=analysis.decision.config_hash,
    )
    assert target is not None
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert {
        "actah_graph",
        "plan_version",
        "propagation_result",
        "cut_analysis",
        "dominator_analysis",
        "local_feasibility",
        "gold_mode",
        "predicted_mode",
        "decision_trace",
        "difference",
        "selector_version",
        "config_hash",
    } <= set(payload)
