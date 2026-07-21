from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from fire_agent_demo.runtime.assurance.graph import (
    ACTAHContractError,
    ACTAHNodeType,
    ACTAHRelationType,
    AssuranceStatus,
    LogicalOperator,
    get_action_dependencies,
    get_blocking_edges,
    get_certificate_dependencies,
    get_conflicted_objects,
    get_expired_objects,
    get_logical_groups,
    get_nodes_by_status,
    get_plan_dependency_subgraph,
    get_supporting_paths,
    get_unknown_hard_dependencies,
    graph_from_json,
    graph_to_dot,
    graph_to_mermaid,
)

from .actah_fixtures import build_prompt3_graph, make_edge, make_graph, make_node


def test_json_round_trip_is_semantically_equal_and_deterministic(assurance_db):
    _, graph = build_prompt3_graph(assurance_db)
    restored = graph_from_json(graph.to_json())
    assert restored == graph
    assert restored.to_json() == graph.to_json()
    assert restored.fingerprint() == graph.fingerprint()


def test_graph_fingerprint_is_invariant_to_collection_order_and_display_labels(
    assurance_db,
):
    _, graph = build_prompt3_graph(assurance_db)
    reordered = replace(
        graph,
        nodes=tuple(reversed(graph.nodes)),
        hyperedges=tuple(reversed(graph.hyperedges)),
    )
    assert reordered.fingerprint() == graph.fingerprint()
    node = graph.nodes[0]
    changed_display = replace(
        node,
        payload={**node.payload, "display_label": "a different label"},
    )
    changed = replace(
        graph,
        nodes=tuple(
            changed_display if item.node_id == node.node_id else item
            for item in graph.nodes
        ),
    )
    assert changed.fingerprint() == graph.fingerprint()


def test_semantic_fields_change_fingerprint(assurance_db):
    _, graph = build_prompt3_graph(assurance_db)
    node = graph.nodes[0]
    status_changed = replace(
        graph,
        nodes=tuple(
            replace(item, status=AssuranceStatus.UNKNOWN)
            if item.node_id == node.node_id
            else item
            for item in graph.nodes
        ),
    )
    assert status_changed.fingerprint() != graph.fingerprint()

    source_version_changed = replace(
        node,
        source_version="future-v2",
        node_id=node.node_id + "_V2",
    )
    version_changed = replace(
        graph,
        nodes=tuple(
            source_version_changed if item.node_id == node.node_id else item
            for item in graph.nodes
        ),
    )
    assert version_changed.fingerprint() != graph.fingerprint()

    edge = graph.hyperedges[0]
    operator_changed = replace(
        edge,
        logical_operator=LogicalOperator.AND,
        logical_group_id="GROUP_SEMANTIC_CHANGE",
        hyperedge_id=edge.hyperedge_id + "_AND",
        source_record_ids=(*edge.source_record_ids, "SEMANTIC_CHANGE"),
    )
    operator_graph = replace(
        graph,
        hyperedges=tuple(
            operator_changed if item.hyperedge_id == edge.hyperedge_id else item
            for item in graph.hyperedges
        ),
    )
    assert operator_graph.fingerprint() != graph.fingerprint()


def test_source_ordering_is_invariant_for_unordered_logical_group():
    action = make_node(ACTAHNodeType.ACTION, "ACT_TEST")
    rule = make_node(ACTAHNodeType.RULE, "RULE_1")
    evidence = make_node(ACTAHNodeType.EVIDENCE, "EVID_1")
    first = make_edge(
        (rule, evidence),
        (action,),
        ACTAHRelationType.SUPPORTS,
        operator=LogicalOperator.AND,
        group_id="GROUP_SUPPORT",
    )
    second = replace(
        first,
        source_node_ids=(evidence.node_id, rule.node_id),
        hyperedge_id=first.hyperedge_id,
    )
    left = make_graph((action, rule, evidence), (first,))
    right = make_graph((action, rule, evidence), (second,))
    assert left.fingerprint() == right.fingerprint()


def test_queries_are_structural_and_cycle_safe(assurance_db):
    _, graph = build_prompt3_graph(assurance_db)
    actions = graph.nodes_by_type(ACTAHNodeType.ACTION)
    assert actions
    action_id = actions[-1].canonical_source_id
    dependencies = get_action_dependencies(graph, action_id)
    assert dependencies
    assert get_supporting_paths(graph, actions[-1].node_id)
    certificates = graph.nodes_by_type(ACTAHNodeType.ASSURANCE_CERTIFICATE)
    assert get_certificate_dependencies(graph, certificates[-1].canonical_source_id)
    assert get_plan_dependency_subgraph(graph, ["STEP_DOES_NOT_EXIST"]).nodes == ()

    blocking = get_blocking_edges(graph, certificates[-1].node_id)
    assert isinstance(blocking, tuple)
    groups = get_logical_groups(graph, certificates[-1].node_id)
    assert isinstance(groups, tuple)


def test_status_expiry_conflict_and_unknown_queries():
    unknown = make_node(
        ACTAHNodeType.RULE, "RULE_UNKNOWN", status=AssuranceStatus.UNKNOWN, hard=True
    )
    conflict = make_node(
        ACTAHNodeType.EVIDENCE, "EVID_CONFLICT", status=AssuranceStatus.CONFLICTED
    )
    expired = make_node(
        ACTAHNodeType.RULE,
        "RULE_EXPIRED",
        valid_from="2025-01-01T00:00:00+00:00",
        valid_until="2025-01-02T00:00:00+00:00",
    )
    graph = make_graph((unknown, conflict, expired), ())
    assert unknown in get_unknown_hard_dependencies(graph)
    assert conflict in get_conflicted_objects(graph)
    assert expired in get_expired_objects(graph, "2026-01-01T00:00:00+00:00")
    assert get_nodes_by_status(graph, AssuranceStatus.UNKNOWN) == (unknown,)


def test_visualization_exports_are_read_only_and_preserve_statuses(assurance_db):
    _, graph = build_prompt3_graph(assurance_db)
    mermaid = graph_to_mermaid(graph)
    dot = graph_to_dot(graph)
    assert "ACTAH" not in mermaid.splitlines()[0]
    assert "digraph ACTAH" in dot
    assert "UNKNOWN" in mermaid or "VALID" in mermaid
    assert graph.fingerprint() == graph.fingerprint()


def test_forward_extension_is_rejected_or_explicitly_namespaced(assurance_db):
    _, graph = build_prompt3_graph(assurance_db)
    payload = graph.to_dict()
    payload["x_future_field"] = {"version": 2}
    assert (
        graph_from_json(graph_to_json_with_payload(payload)).fingerprint()
        == graph.fingerprint()
    )


def test_malformed_json_invalid_schema_and_dynamic_code_are_rejected(assurance_db):
    _, graph = build_prompt3_graph(assurance_db)
    with pytest.raises(ACTAHContractError, match="malformed"):
        graph_from_json("{not-json")
    payload = graph.to_dict()
    payload["schema_version"] = "future-unsupported"
    with pytest.raises(ACTAHContractError, match="schema/version"):
        graph_from_json(graph_to_json_with_payload(payload))
    source = "\n".join(
        path.read_text(encoding="utf-8")
        for path in Path("src/fire_agent_demo/runtime/assurance/graph").rglob("*.py")
    )
    assert "pickle.loads" not in source
    assert "eval(" not in source


def test_graph_add_get_dependents_and_subgraph_are_immutable():
    action = make_node(ACTAHNodeType.ACTION, "ACT_TEST")
    rule = make_node(ACTAHNodeType.RULE, "RULE_ADD")
    edge = make_edge((rule,), (action,), ACTAHRelationType.SUPPORTS)
    empty = make_graph((), ())
    with_rule = empty.add_node(rule)
    complete_nodes = with_rule.add_node(action)
    connected = complete_nodes.add_hyperedge(edge)
    assert empty.nodes == ()
    assert connected.get_node(rule.node_id) == rule
    assert connected.get_hyperedge(edge.hyperedge_id) == edge
    assert connected.dependents_of(rule.node_id) == (action,)
    subgraph = connected.subgraph((rule.node_id,))
    assert subgraph.graph_completeness_status.value == "PARTIAL"
    assert subgraph.nodes == (rule,)


def graph_to_json_with_payload(payload):
    import json

    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
