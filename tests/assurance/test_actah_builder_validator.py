from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from fire_agent_demo.runtime.assurance.graph import (
    ACTAHBuilder,
    ACTAHNodeType,
    ACTAHRelationType,
    AssuranceStatus,
    AuthorityLevel,
    GraphCompletenessStatus,
    LogicalOperator,
)

from .actah_fixtures import (
    compile_prompt3_bundle,
    make_edge,
    make_graph,
    make_node,
    make_state_event,
)
from .prompt3_fixtures import FIXED_TIME, fixed_clock, make_runtime_result


def _build(assurance_db, runtime=None, **builder_options):
    result = compile_prompt3_bundle(assurance_db, runtime=runtime)
    graph = ACTAHBuilder(clock=fixed_clock).build(
        plan_version=result.plan_version,
        plan_dependencies=builder_options.pop(
            "plan_dependencies", result.plan_dependencies
        ),
        certificates=builder_options.pop("certificates", result.assurance_certificates),
        certificate_dependencies=builder_options.pop(
            "certificate_dependencies", result.certificate_dependencies
        ),
        state_snapshot=builder_options.pop("state_snapshot", result.state_snapshot),
        state_events=builder_options.pop("state_events", (make_state_event(),)),
        dependency_compilation_status=builder_options.pop(
            "dependency_compilation_status", result.dependency_compilation_report.status
        ),
        catalog_action_ids=builder_options.pop(
            "catalog_action_ids",
            tuple(
                item["action_id"]
                for item in (runtime or make_runtime_result())["agent_output"][
                    "action_catalog"
                ]
            ),
        ),
        **builder_options,
    )
    return result, graph


def test_complete_prompt3_bundle_builds_all_twelve_node_types(assurance_db):
    _, graph = _build(assurance_db)
    assert {item.node_type for item in graph.nodes} == set(ACTAHNodeType)
    assert graph.graph_completeness_status is GraphCompletenessStatus.COMPLETE
    assert graph.validate().is_valid
    assert graph.real_world_execution_allowed is False


@pytest.mark.parametrize("category", ["RULE", "STATE"])
def test_missing_explicit_category_is_incomplete_not_inferred(assurance_db, category):
    result = compile_prompt3_bundle(assurance_db)
    dependencies = [
        item for item in result.plan_dependencies if item.dependency_type != category
    ]
    retained = {item.dependency_id for item in dependencies}
    links = [
        item
        for item in result.certificate_dependencies
        if item.dependency_id in retained
    ]
    _, graph = _build(
        assurance_db,
        plan_dependencies=dependencies,
        certificate_dependencies=links,
        dependency_compilation_status="INCOMPLETE",
        missing_dependency_categories=(category,),
    )
    assert graph.graph_completeness_status is GraphCompletenessStatus.INCOMPLETE
    assert category in graph.completeness.missing_dependency_categories
    source_type = (
        ACTAHNodeType.RULE if category == "RULE" else ACTAHNodeType.DYNAMIC_STATE
    )
    source_ids = {item.canonical_source_id for item in graph.nodes_by_type(source_type)}
    removed_ids = {
        item.dependency_source_id
        for item in result.plan_dependencies
        if item.dependency_type == category
    }
    assert not (source_ids & removed_ids)


def test_incomplete_and_revoked_certificates_remain_nonvalid(assurance_db):
    result = compile_prompt3_bundle(assurance_db)
    incomplete = [
        replace(
            item, verification_status="INCOMPLETE", release_eligibility="NOT_ELIGIBLE"
        )
        if item.certificate_type == "PLAN"
        else item
        for item in result.assurance_certificates
    ]
    _, graph = _build(assurance_db, certificates=incomplete)
    plan_node = next(
        item
        for item in graph.nodes_by_type(ACTAHNodeType.ASSURANCE_CERTIFICATE)
        if item.payload["certificate_type"] == "PLAN"
    )
    assert plan_node.status is AssuranceStatus.UNKNOWN
    assert graph.graph_completeness_status is GraphCompletenessStatus.INCOMPLETE

    revoked = [
        replace(
            item,
            verification_status="REVOKED",
            release_eligibility="WITHHELD",
            revoked_at=FIXED_TIME,
            revocation_reason="explicit_test_revocation",
        )
        if item.certificate_type == "PLAN"
        else item
        for item in result.assurance_certificates
    ]
    _, revoked_graph = _build(assurance_db, certificates=revoked)
    revoked_node = next(
        item
        for item in revoked_graph.nodes_by_type(ACTAHNodeType.ASSURANCE_CERTIFICATE)
        if item.payload["certificate_type"] == "PLAN"
    )
    assert revoked_node.status is AssuranceStatus.INVALID


@pytest.mark.parametrize(
    "mutation, expected_status",
    [
        ("stale_state", AssuranceStatus.INVALID),
        ("conflicted_evidence", AssuranceStatus.CONFLICTED),
        ("missing_hitl", AssuranceStatus.UNKNOWN),
        ("final_gate_deny", AssuranceStatus.INVALID),
    ],
)
def test_builder_preserves_fail_closed_runtime_states(
    assurance_db, mutation, expected_status
):
    runtime = make_runtime_result()
    if mutation == "stale_state":
        runtime["escp_result"]["proof_carrying_supports"][1]["state_supports"][0][
            "record"
        ]["is_stale"] = True
    elif mutation == "conflicted_evidence":
        runtime["escp_result"]["proof_carrying_supports"][1]["evidence_supports"][0][
            "record"
        ]["conflict_status"] = "unresolved"
    elif mutation == "missing_hitl":
        runtime["hitl_result"] = {}
    elif mutation == "final_gate_deny":
        runtime["final_gate_result"]["release_status"] = "withheld"
        runtime["final_gate_result"]["final_status"] = "withheld"
        runtime["final_gate_result"]["action_briefing_released"] = False
    _, graph = _build(assurance_db, runtime)
    if mutation == "stale_state":
        node_type = ACTAHNodeType.DYNAMIC_STATE
    elif mutation == "conflicted_evidence":
        node_type = ACTAHNodeType.EVIDENCE
    elif mutation == "missing_hitl":
        node_type = ACTAHNodeType.HUMAN_CONFIRMATION
    else:
        node_type = ACTAHNodeType.RELEASE_OBLIGATION
    assert any(
        item.status is expected_status for item in graph.nodes_by_type(node_type)
    )
    assert graph.graph_completeness_status is not GraphCompletenessStatus.COMPLETE


def test_duplicate_dependencies_deduplicate_but_cross_version_sources_do_not_merge(
    assurance_db,
):
    result = compile_prompt3_bundle(assurance_db)
    _, baseline = _build(assurance_db)
    _, duplicate = _build(
        assurance_db,
        plan_dependencies=[*result.plan_dependencies, result.plan_dependencies[0]],
    )
    assert duplicate.fingerprint() == baseline.fingerprint()

    original = next(
        item for item in result.plan_dependencies if item.dependency_type == "RULE"
    )
    second_version = replace(
        original,
        dependency_id=f"{original.dependency_id}_V2",
        source_version="rule-v2",
    )
    _, versioned = _build(
        assurance_db,
        plan_dependencies=[*result.plan_dependencies, second_version],
    )
    matching = [
        item
        for item in versioned.nodes_by_type(ACTAHNodeType.RULE)
        if item.canonical_source_id == original.dependency_source_id
    ]
    assert {item.source_version for item in matching} == {
        original.source_version,
        "rule-v2",
    }
    assert len({item.node_id for item in matching}) == 2


def test_same_bundle_different_compile_time_has_same_semantic_fingerprint(assurance_db):
    result = compile_prompt3_bundle(assurance_db)
    base_options = {
        "plan_version": result.plan_version,
        "plan_dependencies": result.plan_dependencies,
        "certificates": result.assurance_certificates,
        "certificate_dependencies": result.certificate_dependencies,
        "state_snapshot": result.state_snapshot,
        "state_events": (make_state_event(),),
        "dependency_compilation_status": result.dependency_compilation_report.status,
        "catalog_action_ids": ("ACT_PREPARE", "ACT_INSPECT"),
    }
    first = ACTAHBuilder(clock=lambda: "2026-02-01T00:00:00+00:00").build(
        **base_options
    )
    second = ACTAHBuilder(clock=lambda: "2026-03-01T00:00:00+00:00").build(
        **base_options
    )
    assert first.graph_id == second.graph_id
    assert first.created_at != second.created_at
    assert first.fingerprint() == second.fingerprint()


def test_builder_has_no_llm_transport_and_creates_no_implicit_rule_nodes(assurance_db):
    result, graph = _build(assurance_db)
    rule_source_ids = {
        item.dependency_source_id
        for item in result.plan_dependencies
        if item.dependency_type == "RULE"
    }
    assert {
        item.canonical_source_id for item in graph.nodes_by_type(ACTAHNodeType.RULE)
    } == rule_source_ids
    graph_source = "\n".join(
        path.read_text(encoding="utf-8")
        for path in Path("src/fire_agent_demo/runtime/assurance/graph").rglob("*.py")
    )
    assert "OpenAI" not in graph_source
    assert "chat.completions" not in graph_source


def test_event_invalidation_edge_requires_explicit_source_fact(assurance_db):
    event = make_state_event()
    _, graph_without_fact = _build(assurance_db, state_events=(event,))
    assert not graph_without_fact.edges_by_relation(ACTAHRelationType.INVALIDATES)
    explicit = replace(event, payload={"invalidates": ["STATE_EQUIPMENT"]})
    _, graph_with_fact = _build(assurance_db, state_events=(explicit,))
    edges = graph_with_fact.edges_by_relation(ACTAHRelationType.INVALIDATES)
    assert len(edges) == 1
    assert edges[0].provenance.source_contract_type == "StateEvent"


def test_validator_reports_missing_endpoint_illegal_relation_authority_and_temporal_errors():
    action = make_node(ACTAHNodeType.ACTION, "ACT_TEST")
    rule = make_node(ACTAHNodeType.RULE, "RULE_1")
    edge = make_edge((rule,), (action,), ACTAHRelationType.SUPPORTS)
    missing = replace(edge, target_node_ids=("ACTAH_NODE_DOES_NOT_EXIST",))
    report = make_graph((rule,), (missing,)).validate()
    assert "IDENTITY_EDGE_ENDPOINT_MISSING" in report.error_codes

    illegal = make_edge((action,), (rule,), ACTAHRelationType.SUPPORTS)
    report = make_graph((action, rule), (illegal,)).validate()
    assert "TYPE_RELATION_INCOMPATIBLE" in report.error_codes

    cert = make_node(ACTAHNodeType.ASSURANCE_CERTIFICATE, "CERT_1")
    bad_cert = replace(cert, authority_level=AuthorityLevel.AGENT_BRAIN_CANDIDATE)
    report = make_graph((bad_cert,), ()).validate()
    assert "AUTH_AGENT_BRAIN_CERTIFICATE" in report.error_codes

    forged_issuer = replace(
        cert,
        payload={**cert.payload, "issued_by": "agent_brain"},
    )
    report = make_graph((forged_issuer,), ()).validate()
    assert "AUTH_AGENT_BRAIN_CERTIFICATE" in report.error_codes

    safety_override = replace(
        cert,
        payload={**cert.payload, "safety_decision_status": "blocked"},
    )
    report = make_graph((safety_override,), ()).validate()
    assert "AUTH_SAFETY_DENY_OVERRIDDEN" in report.error_codes

    stale = make_node(
        ACTAHNodeType.RULE,
        "RULE_STALE",
        valid_from="2025-01-01T00:00:00+00:00",
        valid_until="2025-02-01T00:00:00+00:00",
    )
    report = make_graph((stale,), ()).validate()
    assert "TEMPORAL_VALID_EXPIRED" in report.error_codes


def test_validator_reports_snapshot_orphan_catalog_and_cycle_policies():
    state = make_node(ACTAHNodeType.DYNAMIC_STATE, "STATE_1")
    bad_state = replace(state, snapshot_id="SNAP_OTHER")
    assert (
        "TEMPORAL_SNAPSHOT_MISMATCH"
        in make_graph((bad_state,), ()).validate().error_codes
    )

    action = make_node(ACTAHNodeType.ACTION, "ACT_EXTERNAL")
    assert (
        "AUTH_CATALOG_EXTERNAL_ACTION"
        in make_graph((action,), ()).validate().error_codes
    )

    step_a = make_node(ACTAHNodeType.PLAN_STEP, "STEP_A")
    step_b = make_node(ACTAHNodeType.PLAN_STEP, "STEP_B")
    edge_ab = make_edge(
        (step_a,),
        (step_b,),
        ACTAHRelationType.ENABLES,
        order_semantics="SOURCE_ORDERED",
    )
    edge_ba = make_edge(
        (step_b,),
        (step_a,),
        ACTAHRelationType.ENABLES,
        order_semantics="SOURCE_ORDERED",
    )
    cycle_graph = make_graph((step_a, step_b), (edge_ab, edge_ba))
    assert "CYCLE_PLAN_STEP_PREDECESSOR" in cycle_graph.validate().error_codes

    lineage_graph = replace(
        make_graph((), ()),
        plan_version_lineage=(("PLANV_A", "PLANV_B"), ("PLANV_B", "PLANV_A")),
    )
    assert "CYCLE_PLAN_VERSION_LINEAGE" in lineage_graph.validate().error_codes

    certificate_lineage_graph = replace(
        make_graph((), ()),
        certificate_lineage=(("CERT_A", "CERT_B"), ("CERT_B", "CERT_A")),
    )
    assert (
        "CYCLE_CERTIFICATE_LINEAGE" in certificate_lineage_graph.validate().error_codes
    )


def test_validator_rejects_cross_scope_and_undersized_logical_groups():
    first = make_node(ACTAHNodeType.RULE, "RULE_GROUP")
    action_a = make_node(ACTAHNodeType.ACTION, "ACT_TEST")
    action_b = make_node(ACTAHNodeType.ACTION, "ACT_OTHER")
    edge_a = make_edge(
        (first,),
        (action_a,),
        ACTAHRelationType.SUPPORTS,
        operator=LogicalOperator.AND,
        group_id="GROUP_CROSS_SCOPE",
    )
    edge_b = make_edge(
        (first,),
        (action_b,),
        ACTAHRelationType.SUPPORTS,
        operator=LogicalOperator.AND,
        group_id="GROUP_CROSS_SCOPE",
    )
    report = make_graph(
        (first, action_a, action_b),
        (edge_a, edge_b),
        catalog_action_ids=("ACT_TEST", "ACT_OTHER"),
    ).validate()
    assert "LOGICAL_GROUP_SCOPE_MISMATCH" in report.error_codes
    assert "LOGICAL_GROUP_TOO_SMALL" in report.error_codes


def test_allowed_provenance_cycle_and_unmarked_status_conflict_policy():
    first = make_node(ACTAHNodeType.EVIDENCE, "EVID_A")
    second = make_node(ACTAHNodeType.EVIDENCE, "EVID_B")
    forward = make_edge((first,), (second,), ACTAHRelationType.CONTRADICTS)
    backward = make_edge((second,), (first,), ACTAHRelationType.CONTRADICTS)
    assert make_graph((first, second), (forward, backward)).validate().is_valid

    action = make_node(ACTAHNodeType.ACTION, "ACT_TEST")
    valid = make_edge((first,), (action,), ACTAHRelationType.SUPPORTS)
    conflicting = replace(
        valid,
        hyperedge_id=valid.hyperedge_id + "_ALT",
        source_record_ids=("ALT_RECORD",),
        status=AssuranceStatus.INVALID,
    )
    report = make_graph((first, action), (valid, conflicting)).validate()
    assert "LOGICAL_CONFLICT_UNMARKED" in report.error_codes


def test_hard_unknown_graph_is_structurally_valid_but_not_complete():
    unknown = make_node(
        ACTAHNodeType.RULE,
        "RULE_UNKNOWN",
        status=AssuranceStatus.UNKNOWN,
        hard=True,
    )
    graph = make_graph((unknown,), (), completeness=GraphCompletenessStatus.INCOMPLETE)
    assert graph.validate().is_valid
    assert graph.graph_completeness_status is GraphCompletenessStatus.INCOMPLETE
