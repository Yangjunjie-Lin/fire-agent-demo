"""Build and persist one ACTAH graph from the Prompt 3 offline bundle.

The script is deliberately explicit and offline. From a source checkout use:
``PYTHONPATH=src;. python scripts/a_cham/build_actah_graph.py --db ... --output-dir ...```
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from fire_agent_demo.runtime.assurance.adapters import (
    InitialAssuranceCompilationService,
)
from fire_agent_demo.runtime.assurance.contracts import (
    STATE_EVENT_SCHEMA_VERSION,
    StateEvent,
)
from fire_agent_demo.runtime.assurance.graph import (
    ACTAHBuilder,
    graph_to_dot,
    graph_to_mermaid,
)
from fire_agent_demo.runtime.assurance.storage import (
    ACTAHGraphSnapshotRepository,
    AssuranceCertificateRepository,
    CertificateDependencyRepository,
    PlanDependencyRepository,
    PlanVersionRepository,
    StateEventRepository,
    StateSnapshotRepository,
    connect_assurance_database,
)

from scripts.a_cham.compile_initial_assurance import _fixture


FIXED_TIME = "2026-01-02T03:04:05+00:00"


def _fixture_event() -> StateEvent:
    return StateEvent(
        event_id="STATE_EVENT_FIXTURE",
        scene_id="SCENE_FIXTURE",
        incident_id="INCIDENT_FIXTURE",
        entity_id="EQUIPMENT_1",
        event_type="STATE_OBSERVED",
        previous_state=None,
        new_state={"status": "ready"},
        payload={},
        observed_at=FIXED_TIME,
        received_at=FIXED_TIME,
        source="offline_fixture",
        confidence=0.95,
        source_version="event-v1",
        related_snapshot_id=None,
        schema_version=STATE_EVENT_SCHEMA_VERSION,
        created_at=FIXED_TIME,
        updated_at=FIXED_TIME,
        provenance={"fixture": True},
        metadata={},
    )


def _ensure_prompt3_bundle(connection):
    plans = PlanVersionRepository(connection).list_by_plan("PLAN_OFFLINE")
    if plans:
        return
    runtime_result, state_input = _fixture()
    InitialAssuranceCompilationService(
        connection, clock=lambda: FIXED_TIME
    ).compile_and_persist(runtime_result, state_input=state_input)


def build_graph(connection):
    _ensure_prompt3_bundle(connection)
    plan = PlanVersionRepository(connection).list_by_plan("PLAN_OFFLINE")[-1]
    dependencies = PlanDependencyRepository(connection).list_by_plan_version(
        plan.plan_version_id
    )
    certificates = AssuranceCertificateRepository(connection).list_by_plan_version(
        plan.plan_version_id
    )
    links = []
    for certificate in certificates:
        links.extend(
            CertificateDependencyRepository(connection).list_by_certificate(
                certificate.certificate_id
            )
        )
    snapshot = (
        StateSnapshotRepository(connection).get(plan.based_on_snapshot_id)
        if plan.based_on_snapshot_id
        else None
    )
    events = StateEventRepository(connection).list_by_scene(
        plan.scene_id, plan.incident_id
    )
    if not events:
        events = [_fixture_event()]
    graph = ACTAHBuilder(clock=lambda: FIXED_TIME).build(
        plan_version=plan,
        plan_dependencies=dependencies,
        certificates=certificates,
        certificate_dependencies=links,
        state_snapshot=snapshot,
        state_events=events,
        dependency_compilation_status="COMPLETE",
        catalog_action_ids=tuple(step["action_id"] for step in plan.plan_steps),
    )
    return graph


def _summary(graph, round_trip_equal: bool) -> dict[str, object]:
    validation = graph.validate()
    return {
        "graph_id": graph.graph_id,
        "plan_version_id": graph.plan_version_id,
        "snapshot_id": graph.snapshot_id,
        "node_count_by_type": dict(
            sorted(Counter(item.node_type.value for item in graph.nodes).items())
        ),
        "edge_count_by_relation": dict(
            sorted(
                Counter(item.relation_type.value for item in graph.hyperedges).items()
            )
        ),
        "logical_group_count_by_operator": dict(
            sorted(
                Counter(
                    item.logical_operator.value
                    for item in graph.hyperedges
                    if item.logical_operator.value != "NONE"
                ).items()
            )
        ),
        "status_count": dict(
            sorted(
                Counter(
                    item.status.value for item in (*graph.nodes, *graph.hyperedges)
                ).items()
            )
        ),
        "hard_unknown_count": sum(
            item.is_hard and item.status.value == "UNKNOWN"
            for item in (*graph.nodes, *graph.hyperedges)
        ),
        "conflict_count": sum(
            item.status.value == "CONFLICTED"
            for item in (*graph.nodes, *graph.hyperedges)
        ),
        "completeness_status": graph.graph_completeness_status.value,
        "validation_error_count": len(validation.errors),
        "validation_error_codes": list(validation.error_codes),
        "fingerprint": graph.fingerprint(),
        "round_trip_equal": round_trip_equal,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--db", required=True, help="explicit local SQLite assurance database"
    )
    parser.add_argument(
        "--output-dir", required=True, help="explicit local artifact directory"
    )
    args = parser.parse_args(argv)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    connection = connect_assurance_database(args.db)
    try:
        repository = ACTAHGraphSnapshotRepository(connection)
        graph = build_graph(connection)
        existing = repository.get(graph.graph_id)
        if existing is None:
            repository.create(graph)
            connection.commit()
            persisted = repository.get(graph.graph_id)
        else:
            persisted = existing
        round_trip_equal = (
            persisted == graph and persisted.fingerprint() == graph.fingerprint()
        )
        (output_dir / "actah_graph.json").write_text(
            graph.to_json() + "\n", encoding="utf-8"
        )
        (output_dir / "actah_graph.mmd").write_text(
            graph_to_mermaid(graph), encoding="utf-8"
        )
        (output_dir / "actah_graph.dot").write_text(
            graph_to_dot(graph), encoding="utf-8"
        )
        print(
            json.dumps(
                _summary(graph, round_trip_equal),
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
        )
        return 0 if graph.validate().is_valid and round_trip_equal else 1
    finally:
        connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
