from __future__ import annotations

from dataclasses import replace

import pytest

from fire_agent_demo.runtime.assurance.contracts.common import ContractValidationError
from fire_agent_demo.runtime.assurance.graph import (
    ACTAHNodeType,
    ACTAHRelationType,
    AssuranceStatus,
    LogicalOperator,
    ThresholdOperator,
    ThresholdSpec,
)
from fire_agent_demo.runtime.assurance.invalidation import (
    AssuranceChangeEventType,
    EventAdmissionService,
    EventAdmissionStatus,
    LogicalGroupEvaluator,
    build_change_event,
)
from fire_agent_demo.runtime.assurance.invalidation.contracts import (
    AssuranceChangeEvent,
)

from .actah_fixtures import make_edge, make_graph, make_node


T0 = "2026-01-02T03:04:05+00:00"
T1 = "2026-01-02T03:04:06+00:00"


def _event(
    event_type: str,
    *,
    subject_type: str = "DYNAMIC_STATE",
    subject_id: str = "STATE_1",
    **changes,
):
    return build_change_event(
        event_type=event_type,
        scene_id=changes.pop("scene_id", "SCENE_TEST"),
        incident_id=changes.pop("incident_id", "INCIDENT_TEST"),
        plan_id=changes.pop("plan_id", "PLAN_TEST"),
        plan_version_id=changes.pop("plan_version_id", "PLANV_TEST"),
        subject_type=subject_type,
        subject_id=subject_id,
        subject_version_before=changes.pop("subject_version_before", "v1"),
        subject_version_after=changes.pop("subject_version_after", "v2"),
        observed_at=changes.pop("observed_at", T1),
        received_at=changes.pop("received_at", T1),
        effective_at=changes.pop("effective_at", T1),
        source=changes.pop("source", "state_source"),
        authority_level=changes.pop("authority_level", "STATE_SOURCE"),
        previous_status=changes.pop("previous_status", "VALID"),
        new_status=changes.pop("new_status", "INVALID"),
        payload=changes.pop("payload", {}),
        provenance={"fixture": True},
    )


@pytest.mark.parametrize(
    "event_type", [item.value for item in AssuranceChangeEventType]
)
def test_all_eight_event_types_have_stable_round_trip(event_type):
    subject_type = {
        "EVIDENCE_CONTRADICTED": "EVIDENCE",
        "RULE_SUPERSEDED": "RULE",
        "CONFIRMATION_EXPIRED": "HUMAN_CONFIRMATION",
        "RESOURCE_VERSION_CHANGED": "RESOURCE_VERSION",
        "HARD_BLOCK_ACTIVATED": "SAFETY_OBLIGATION",
    }.get(event_type, "DYNAMIC_STATE")
    authority = {
        "EVIDENCE_CONTRADICTED": "EVIDENCE_SOURCE",
        "RULE_SUPERSEDED": "RULE_AUTHORITY",
        "CONFIRMATION_EXPIRED": "HITL_AUTHORITY",
        "RESOURCE_VERSION_CHANGED": "RESOURCE_SYSTEM",
        "HARD_BLOCK_ACTIVATED": "SAFETY_AUTHORITY",
    }.get(event_type, "STATE_SOURCE")
    event = _event(event_type, subject_type=subject_type, authority_level=authority)
    assert AssuranceChangeEvent.from_json(event.to_json()) == event
    assert event.event_id.startswith("ACHANGE_")


def test_event_contract_rejects_illegal_type_subject_time_and_agent_authority():
    with pytest.raises(ContractValidationError):
        _event("NOT_A_FROZEN_EVENT")
    with pytest.raises(ContractValidationError):
        _event("STATE_CHANGED", subject_type="ACTION")
    with pytest.raises(ContractValidationError):
        build_change_event(
            event_type="STATE_CHANGED",
            scene_id="SCENE_TEST",
            incident_id="INCIDENT_TEST",
            subject_type="DYNAMIC_STATE",
            subject_id="STATE_1",
            subject_version_before="v1",
            subject_version_after="v2",
            observed_at=T1,
            received_at=T0,
            effective_at=T1,
            source="state_source",
            authority_level="STATE_SOURCE",
        )


def test_event_admission_rejects_scope_version_time_and_unknown_subject():
    state = make_node(
        ACTAHNodeType.DYNAMIC_STATE, "STATE_1", hard=True, source_version="v1"
    )
    action = make_node(ACTAHNodeType.ACTION, "ACT_TEST", hard=True)
    graph = make_graph(
        (state, action),
        (make_edge((state,), (action,), ACTAHRelationType.SUPPORTS, hard=True),),
    )
    plan = type(
        "Plan",
        (),
        {
            "scene_id": "SCENE_TEST",
            "incident_id": "INCIDENT_TEST",
            "plan_id": "PLAN_TEST",
            "plan_version_id": "PLANV_TEST",
        },
    )()
    dependency = type(
        "Dependency",
        (),
        {
            "dependency_source_id": "STATE_1",
            "dependency_type": "STATE",
            "source_version": "v1",
            "snapshot_id": None,
        },
    )()
    service = EventAdmissionService()
    valid = _event("STATE_CHANGED")
    assert (
        service.admit(
            event=valid,
            graph=graph,
            plan_version=plan,
            dependencies=(dependency,),
            at_time=T1,
        ).status
        == EventAdmissionStatus.ADMITTED.value
    )
    wrong_scope = _event("STATE_CHANGED", scene_id="OTHER_SCENE")
    wrong_result = service.admit(
        event=wrong_scope,
        graph=graph,
        plan_version=plan,
        dependencies=(dependency,),
        at_time=T1,
    )
    assert wrong_result.status == EventAdmissionStatus.REJECTED.value
    assert "SCOPE_SCENE_INCIDENT_MISMATCH" in wrong_result.reason_codes
    unknown = _event("STATE_CHANGED", subject_id="STATE_UNKNOWN")
    result = service.admit(
        event=unknown,
        graph=graph,
        plan_version=plan,
        dependencies=(dependency,),
        at_time=T1,
    )
    assert result.status == EventAdmissionStatus.REJECTED.value
    assert "UNKNOWN_EVENT_SUBJECT" in result.reason_codes
    unauthorized = _event("STATE_CHANGED", authority_level="agent_brain")
    result = service.admit(
        event=unauthorized,
        graph=graph,
        plan_version=plan,
        dependencies=(dependency,),
        at_time=T1,
    )
    assert result.status == EventAdmissionStatus.REJECTED.value
    assert "AGENT_BRAIN_EVENT_AUTHORITY_FORBIDDEN" in result.reason_codes


@pytest.mark.parametrize(
    ("event", "reason"),
    [
        (
            _event("STATE_CHANGED", subject_version_before="older"),
            "SOURCE_VERSION_MISMATCH",
        ),
        (
            _event("STATE_CHANGED", plan_version_id="PLANV_OTHER"),
            "SCOPE_PLAN_VERSION_MISMATCH",
        ),
        (
            _event(
                "STATE_CHANGED",
                observed_at="2026-01-02T03:04:07+00:00",
                received_at="2026-01-02T03:04:07+00:00",
                effective_at="2026-01-02T03:04:07+00:00",
            ),
            "FUTURE_EVENT",
        ),
        (
            _event(
                "STATE_CHANGED",
                observed_at="2026-01-02T03:04:04+00:00",
                received_at="2026-01-02T03:04:04+00:00",
                effective_at="2026-01-02T03:04:04+00:00",
            ),
            "STALE_EVENT",
        ),
        (
            _event("STATE_CHANGED", authority_level="untrusted_source"),
            "EVENT_AUTHORITY_REJECTED",
        ),
    ],
)
def test_event_admission_rejects_invalid_version_plan_time_and_authority(event, reason):
    state = make_node(
        ACTAHNodeType.DYNAMIC_STATE, "STATE_1", hard=True, source_version="v1"
    )
    graph = make_graph((state,), ())
    plan = type(
        "Plan",
        (),
        {
            "scene_id": "SCENE_TEST",
            "incident_id": "INCIDENT_TEST",
            "plan_id": "PLAN_TEST",
            "plan_version_id": "PLANV_TEST",
        },
    )()
    dependency = type(
        "Dependency",
        (),
        {
            "dependency_source_id": "STATE_1",
            "dependency_type": "STATE",
            "source_version": "v1",
            "snapshot_id": None,
        },
    )()
    result = EventAdmissionService().admit(
        event=event,
        graph=graph,
        plan_version=plan,
        dependencies=(dependency,),
        at_time=T1,
    )
    assert result.status == EventAdmissionStatus.REJECTED.value
    assert reason in result.reason_codes


def test_duplicate_and_out_of_order_events_are_not_admitted():
    state = make_node(ACTAHNodeType.DYNAMIC_STATE, "STATE_1", source_version="v1")
    graph = make_graph((state,), ())
    plan = type(
        "Plan",
        (),
        {
            "scene_id": "SCENE_TEST",
            "incident_id": "INCIDENT_TEST",
            "plan_id": "PLAN_TEST",
            "plan_version_id": "PLANV_TEST",
        },
    )()
    dependency = type(
        "Dependency",
        (),
        {
            "dependency_source_id": "STATE_1",
            "dependency_type": "STATE",
            "source_version": "v1",
            "snapshot_id": None,
        },
    )()
    event = _event("STATE_CHANGED")
    service = EventAdmissionService()
    duplicate = service.admit(
        event=event,
        graph=graph,
        plan_version=plan,
        dependencies=(dependency,),
        at_time=T1,
        duplicate_event_ids=(event.event_id,),
    )
    assert duplicate.status == EventAdmissionStatus.DUPLICATE.value
    older = _event("STATE_CHANGED", effective_at=T0)
    result = service.admit(
        event=older,
        graph=graph,
        plan_version=plan,
        dependencies=(dependency,),
        at_time=T1,
        prior_events=(event,),
    )
    assert result.status == EventAdmissionStatus.REJECTED.value
    assert "OUT_OF_ORDER_EVENT" in result.reason_codes


def _logical_graph(
    operator: LogicalOperator,
    statuses: tuple[AssuranceStatus, ...],
    *,
    threshold: ThresholdSpec | None = None,
):
    members = tuple(
        make_node(ACTAHNodeType.EVIDENCE, f"E_{index}", status=status)
        for index, status in enumerate(statuses)
    )
    target = make_node(ACTAHNodeType.ACTION, "ACT_TEST")
    relation = (
        ACTAHRelationType.BLOCKS
        if operator is LogicalOperator.NOT
        else ACTAHRelationType.SUPPORTS
    )
    edge = make_edge(
        members,
        (target,),
        relation,
        operator=operator,
        group_id="GROUP_TEST" if operator is not LogicalOperator.NONE else None,
        threshold=threshold,
        hard=operator in {LogicalOperator.AND, LogicalOperator.NOT},
    )
    return make_graph((*members, target), (edge,)), edge


@pytest.mark.parametrize(
    ("operator", "statuses", "expected"),
    [
        (LogicalOperator.AND, (AssuranceStatus.VALID, AssuranceStatus.VALID), "VALID"),
        (
            LogicalOperator.AND,
            (AssuranceStatus.VALID, AssuranceStatus.INVALID),
            "INVALID",
        ),
        (
            LogicalOperator.AND,
            (AssuranceStatus.VALID, AssuranceStatus.UNKNOWN),
            "UNKNOWN",
        ),
        (
            LogicalOperator.AND,
            (AssuranceStatus.VALID, AssuranceStatus.CONFLICTED),
            "CONFLICTED",
        ),
        (LogicalOperator.OR, (AssuranceStatus.INVALID, AssuranceStatus.VALID), "VALID"),
        (
            LogicalOperator.OR,
            (AssuranceStatus.INVALID, AssuranceStatus.INVALID),
            "INVALID",
        ),
        (
            LogicalOperator.OR,
            (AssuranceStatus.UNKNOWN, AssuranceStatus.INVALID),
            "UNKNOWN",
        ),
        (
            LogicalOperator.OR,
            (AssuranceStatus.CONFLICTED, AssuranceStatus.INVALID),
            "CONFLICTED",
        ),
        (LogicalOperator.NOT, (AssuranceStatus.VALID,), "INVALID"),
        (LogicalOperator.NOT, (AssuranceStatus.INVALID,), "VALID"),
        (LogicalOperator.NOT, (AssuranceStatus.UNKNOWN,), "UNKNOWN"),
    ],
)
def test_logical_group_status_lattice(operator, statuses, expected):
    graph, edge = _logical_graph(operator, statuses)
    result = LogicalGroupEvaluator().evaluate(graph=graph, hyperedge=edge, at_time=T1)
    assert result.status == expected


def test_threshold_pass_fail_missing_and_unit_mismatch():
    threshold = ThresholdSpec(
        field="confidence",
        operator=ThresholdOperator.CONFIDENCE_GTE,
        expected_value=0.8,
        unit=None,
        aggregation="MIN",
        minimum_count=1,
        window_seconds=None,
    )
    graph, edge = _logical_graph(
        LogicalOperator.THRESHOLD, (AssuranceStatus.VALID,), threshold=threshold
    )
    assert (
        LogicalGroupEvaluator().evaluate(graph=graph, hyperedge=edge, at_time=T1).status
        == "VALID"
    )
    low = replace(graph.node_map[edge.source_node_ids[0]], confidence=0.2)
    low_graph = replace(
        graph,
        nodes=tuple(
            low if item.node_id == low.node_id else item for item in graph.nodes
        ),
    )
    assert (
        LogicalGroupEvaluator()
        .evaluate(graph=low_graph, hyperedge=edge, at_time=T1)
        .status
        == "INVALID"
    )
    missing = replace(
        edge,
        threshold_spec=replace(
            threshold, field="missing", operator=ThresholdOperator.GTE
        ),
    )
    assert (
        LogicalGroupEvaluator()
        .evaluate(graph=graph, hyperedge=missing, at_time=T1)
        .status
        == "UNKNOWN"
    )
    source = graph.node_map[edge.source_node_ids[0]]
    unit_node = replace(source, payload={**source.payload, "unit": "F"})
    unit_graph = replace(
        graph,
        nodes=tuple(
            unit_node if item.node_id == unit_node.node_id else item
            for item in graph.nodes
        ),
    )
    unit_edge = replace(edge, threshold_spec=replace(threshold, unit="C"))
    assert (
        LogicalGroupEvaluator()
        .evaluate(graph=unit_graph, hyperedge=unit_edge, at_time=T1)
        .status
        == "UNKNOWN"
    )
