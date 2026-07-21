from __future__ import annotations

from typing import Any

from fire_agent_demo.runtime.assurance.adapters import (
    InitialAssuranceCompilationService,
)
from fire_agent_demo.runtime.assurance.contracts import (
    STATE_EVENT_SCHEMA_VERSION,
    StateEvent,
    stable_hash,
)
from fire_agent_demo.runtime.assurance.graph import (
    ACTAHBuilder,
    ACTAHCompletenessReport,
    ACTAHGraph,
    ACTAHHyperedge,
    ACTAHNode,
    ACTAHNodeType,
    ACTAHProvenance,
    ACTAHRelationType,
    AssuranceStatus,
    AuthorityLevel,
    GRAPH_SCHEMA_VERSION,
    GRAPH_VERSION,
    GraphCompletenessStatus,
    LogicalOperator,
    ThresholdSpec,
    stable_hyperedge_id,
    stable_node_id,
)

from .prompt3_fixtures import (
    FIXED_TIME,
    fixed_clock,
    make_runtime_result,
    make_state_input,
)


def provenance(record_id: str = "SOURCE_1") -> ACTAHProvenance:
    return ACTAHProvenance(
        source_contract_type="TestContract",
        source_record_id=record_id,
        source_file_or_repository="tests.assurance",
        source_hash=stable_hash({"record_id": record_id}),
        compiler_name="test_builder",
        compiler_version="v1",
        compiled_at=FIXED_TIME,
        trace_id="TRACE_FIXTURE",
        run_id="RUN_FIXTURE",
    )


def authority_for_type(node_type: ACTAHNodeType) -> AuthorityLevel:
    return {
        ACTAHNodeType.ACTION: AuthorityLevel.ESCP_VERIFIED,
        ACTAHNodeType.PLAN_STEP: AuthorityLevel.ESCP_VERIFIED,
        ACTAHNodeType.SAFETY_OBLIGATION: AuthorityLevel.SAFETY_AUTHORITY,
        ACTAHNodeType.RULE: AuthorityLevel.RULE_AUTHORITY,
        ACTAHNodeType.EVIDENCE: AuthorityLevel.EVIDENCE_SOURCE,
        ACTAHNodeType.DYNAMIC_STATE: AuthorityLevel.STATE_SOURCE,
        ACTAHNodeType.PRECONDITION: AuthorityLevel.ESCP_VERIFIED,
        ACTAHNodeType.HUMAN_CONFIRMATION: AuthorityLevel.HITL_AUTHORITY,
        ACTAHNodeType.RESOURCE_VERSION: AuthorityLevel.SYSTEM_DERIVED,
        ACTAHNodeType.RELEASE_OBLIGATION: AuthorityLevel.FINAL_GATE_AUTHORITY,
        ACTAHNodeType.ASSURANCE_CERTIFICATE: AuthorityLevel.SAFETY_AUTHORITY,
        ACTAHNodeType.EVENT: AuthorityLevel.STATE_SOURCE,
    }[node_type]


def make_node(
    node_type: ACTAHNodeType,
    source_id: str,
    *,
    status: AssuranceStatus = AssuranceStatus.VALID,
    hard: bool = False,
    source_version: str = "v1",
    valid_from: str | None = None,
    valid_until: str | None = None,
    payload: dict[str, Any] | None = None,
) -> ACTAHNode:
    node_payload = {
        "payload_schema_version": "a-cham-actah-payload-v1",
        "kind": node_type.value,
        **(payload or {}),
    }
    if node_type is ACTAHNodeType.ASSURANCE_CERTIFICATE:
        node_payload.setdefault("certificate_id", source_id)
        node_payload.setdefault("certificate_type", "PLAN")
        node_payload.setdefault("plan_version_id", "PLANV_TEST")
        node_payload.setdefault(
            "verification_status",
            "VERIFIED" if status is AssuranceStatus.VALID else "INCOMPLETE",
        )
        node_payload.setdefault("release_eligibility", "NOT_ELIGIBLE")
        node_payload.setdefault("issued_by", "deterministic_safety_assurance_engine")
        node_payload.setdefault("final_gate_reference", {})
    if node_type is ACTAHNodeType.PLAN_STEP:
        node_payload.setdefault("action_id", "ACT_TEST")
        node_payload.setdefault("action_node_id", "MISSING_UNTIL_GRAPH")
        node_payload.setdefault("plan_step_id", source_id)
        node_payload.setdefault("ordinal", 0)
    node_snapshot_id = (
        "SNAP_TEST"
        if node_type
        in {ACTAHNodeType.DYNAMIC_STATE, ACTAHNodeType.ASSURANCE_CERTIFICATE}
        else None
    )
    return ACTAHNode(
        node_id=stable_node_id(
            node_type, source_id, "PLANV_TEST", node_snapshot_id, source_version
        ),
        node_type=node_type,
        canonical_source_id=source_id,
        scene_id="SCENE_TEST",
        incident_id="INCIDENT_TEST",
        plan_id="PLAN_TEST",
        plan_version_id="PLANV_TEST",
        status=status,
        is_hard=hard,
        criticality="HIGH" if hard else "MEDIUM",
        confidence=1.0 if status is AssuranceStatus.VALID else 0.0,
        authority_level=authority_for_type(node_type),
        valid_from=valid_from,
        valid_until=valid_until,
        observed_at=valid_from if node_type is ACTAHNodeType.DYNAMIC_STATE else None,
        issued_at=valid_from
        if node_type is ACTAHNodeType.ASSURANCE_CERTIFICATE
        else None,
        revoked_at=None,
        source_version=source_version,
        snapshot_id=node_snapshot_id,
        provenance=provenance(source_id),
        payload=node_payload,
    )


def make_edge(
    sources: tuple[ACTAHNode, ...],
    targets: tuple[ACTAHNode, ...],
    relation: ACTAHRelationType,
    *,
    operator: LogicalOperator = LogicalOperator.NONE,
    status: AssuranceStatus = AssuranceStatus.VALID,
    threshold: ThresholdSpec | None = None,
    group_id: str | None = None,
    hard: bool = False,
    order_semantics: str = "UNORDERED",
) -> ACTAHHyperedge:
    records = tuple(item.canonical_source_id or item.node_id for item in sources)
    return ACTAHHyperedge(
        hyperedge_id=stable_hyperedge_id(
            tuple(item.node_id for item in sources),
            tuple(item.node_id for item in targets),
            relation,
            operator,
            group_id,
            records,
        ),
        source_node_ids=tuple(item.node_id for item in sources),
        target_node_ids=tuple(item.node_id for item in targets),
        relation_type=relation,
        logical_operator=operator,
        logical_group_id=group_id,
        threshold_spec=threshold,
        is_hard=hard,
        criticality="HIGH" if hard else "MEDIUM",
        confidence=1.0 if status is AssuranceStatus.VALID else 0.0,
        authority_level=sources[0].authority_level.value
        if sources[0].authority_level
        else None,
        valid_from=None,
        valid_until=None,
        source_version="v1",
        snapshot_id=None,
        order_semantics=order_semantics,
        provenance=provenance(records[0]),
        source_record_ids=records,
        status=status,
    )


def make_graph(
    nodes: tuple[ACTAHNode, ...],
    edges: tuple[ACTAHHyperedge, ...],
    *,
    completeness: GraphCompletenessStatus = GraphCompletenessStatus.COMPLETE,
    catalog_action_ids: tuple[str, ...] = ("ACT_TEST",),
) -> ACTAHGraph:
    return ACTAHGraph(
        graph_id="ACTAH_GRAPH_TEST",
        scene_id="SCENE_TEST",
        incident_id="INCIDENT_TEST",
        plan_id="PLAN_TEST",
        plan_version_id="PLANV_TEST",
        snapshot_id="SNAP_TEST",
        catalog_action_ids=catalog_action_ids,
        nodes=nodes,
        hyperedges=edges,
        plan_version_lineage=(),
        certificate_lineage=(),
        graph_completeness_status=completeness,
        completeness=ACTAHCompletenessReport(
            missing_node_types=(),
            missing_dependency_categories=(),
            unresolved_references=(),
            temporal_violations=(),
            authority_violations=(),
            logical_violations=(),
            warnings=(),
            dependency_compilation_status="COMPLETE"
            if completeness is GraphCompletenessStatus.COMPLETE
            else "INCOMPLETE",
        ),
        schema_version=GRAPH_SCHEMA_VERSION,
        graph_version=GRAPH_VERSION,
        created_at=FIXED_TIME,
        source_bundle_hash=stable_hash({"test": True}),
        real_world_execution_allowed=False,
    )


def make_state_event() -> StateEvent:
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


def compile_prompt3_bundle(connection, *, persist: bool = False, runtime=None):
    return InitialAssuranceCompilationService(
        connection, clock=fixed_clock
    ).compile_and_persist(
        runtime or make_runtime_result(),
        state_input=make_state_input(),
        dry_run=not persist,
    )


def build_prompt3_graph(connection, *, persist_bundle: bool = False, runtime=None):
    runtime_payload = runtime or make_runtime_result()
    result = compile_prompt3_bundle(
        connection, persist=persist_bundle, runtime=runtime_payload
    )
    graph = ACTAHBuilder(clock=fixed_clock).build(
        plan_version=result.plan_version,
        plan_dependencies=result.plan_dependencies,
        certificates=result.assurance_certificates,
        certificate_dependencies=result.certificate_dependencies,
        state_snapshot=result.state_snapshot,
        state_events=(make_state_event(),),
        dependency_compilation_status=result.dependency_compilation_report.status,
        missing_dependency_categories=result.dependency_compilation_report.missing_dependency_categories,
        catalog_action_ids=tuple(
            item["action_id"]
            for item in runtime_payload["agent_output"]["action_catalog"]
        ),
    )
    return result, graph


__all__ = [
    "authority_for_type",
    "build_prompt3_graph",
    "compile_prompt3_bundle",
    "make_edge",
    "make_graph",
    "make_node",
    "make_state_event",
    "provenance",
]
