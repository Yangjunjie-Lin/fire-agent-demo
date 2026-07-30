from __future__ import annotations

import pytest

from fire_agent_demo.runtime.assurance.graph import (
    ACTAHNodeType,
    ACTAHRelationType,
    AssuranceStatus,
    GraphCompletenessStatus,
    LogicalOperator,
    ThresholdOperator,
    ThresholdSpec,
)

from .actah_fixtures import make_edge, make_graph, make_node


def test_case_a_single_required_rule_support():
    rule = make_node(ACTAHNodeType.RULE, "RULE_A", hard=True)
    action = make_node(ACTAHNodeType.ACTION, "ACT_TEST", hard=True)
    edge = make_edge((rule,), (action,), ACTAHRelationType.SUPPORTS, hard=True)
    graph = make_graph((rule, action), (edge,))
    assert graph.validate().is_valid
    assert graph.dependencies_of(action.node_id) == (rule,)


def test_case_b_heterogeneous_and_support():
    rule = make_node(ACTAHNodeType.RULE, "RULE_B", hard=True)
    state = make_node(ACTAHNodeType.DYNAMIC_STATE, "STATE_B", hard=True)
    confirmation = make_node(ACTAHNodeType.HUMAN_CONFIRMATION, "CONFIRM_B", hard=True)
    action = make_node(ACTAHNodeType.ACTION, "ACT_TEST", hard=True)
    edge = make_edge(
        (rule, state, confirmation),
        (action,),
        ACTAHRelationType.SUPPORTS,
        operator=LogicalOperator.AND,
        group_id="GROUP_CASE_B",
        hard=True,
    )
    graph = make_graph((rule, state, confirmation, action), (edge,))
    assert graph.validate().is_valid
    assert edge.logical_operator is LogicalOperator.AND


def test_case_c_or_alternative_evidence():
    evidence_a = make_node(ACTAHNodeType.EVIDENCE, "EVID_C_A")
    evidence_b = make_node(ACTAHNodeType.EVIDENCE, "EVID_C_B")
    action = make_node(ACTAHNodeType.ACTION, "ACT_TEST")
    edge = make_edge(
        (evidence_a, evidence_b),
        (action,),
        ACTAHRelationType.SUPPORTS,
        operator=LogicalOperator.OR,
        group_id="GROUP_CASE_C",
    )
    assert make_graph((evidence_a, evidence_b, action), (edge,)).validate().is_valid


def test_case_d_not_blocker_does_not_treat_unknown_as_satisfied():
    collapse = make_node(
        ACTAHNodeType.DYNAMIC_STATE,
        "COLLAPSE_RISK",
        status=AssuranceStatus.UNKNOWN,
        hard=True,
    )
    enter = make_node(ACTAHNodeType.ACTION, "ACT_TEST", hard=True)
    edge = make_edge(
        (collapse,),
        (enter,),
        ACTAHRelationType.BLOCKS,
        operator=LogicalOperator.NOT,
        status=AssuranceStatus.UNKNOWN,
        group_id="GROUP_CASE_D",
        hard=True,
    )
    graph = make_graph(
        (collapse, enter),
        (edge,),
        completeness=GraphCompletenessStatus.INCOMPLETE,
    )
    assert graph.validate().is_valid
    assert edge.status is AssuranceStatus.UNKNOWN


def test_case_e_threshold_is_data_not_executable_code():
    evidence = make_node(ACTAHNodeType.EVIDENCE, "EVID_E")
    obligation = make_node(ACTAHNodeType.SAFETY_OBLIGATION, "EVIDENCE_VALID_E")
    threshold = ThresholdSpec(
        field="confidence",
        operator=ThresholdOperator.CONFIDENCE_GTE,
        expected_value=0.8,
        unit=None,
        aggregation="MIN",
        minimum_count=1,
        window_seconds=None,
    )
    edge = make_edge(
        (evidence,),
        (obligation,),
        ACTAHRelationType.SUPPORTS,
        operator=LogicalOperator.THRESHOLD,
        threshold=threshold,
        group_id="GROUP_CASE_E",
    )
    assert make_graph((evidence, obligation), (edge,)).validate().is_valid
    assert edge.threshold_spec.expected_value == 0.8


def test_case_f_multilevel_assurance_chain():
    rule = make_node(ACTAHNodeType.RULE, "RULE_F")
    state = make_node(ACTAHNodeType.DYNAMIC_STATE, "STATE_F")
    action = make_node(ACTAHNodeType.ACTION, "ACT_TEST")
    step = make_node(
        ACTAHNodeType.PLAN_STEP,
        "STEP_F",
        payload={"action_id": "ACT_TEST", "action_node_id": action.node_id},
    )
    certificate = make_node(ACTAHNodeType.ASSURANCE_CERTIFICATE, "CERT_F")
    release = make_node(ACTAHNodeType.RELEASE_OBLIGATION, "RELEASE_F")
    edges = (
        make_edge(
            (rule, state),
            (action,),
            ACTAHRelationType.SUPPORTS,
            operator=LogicalOperator.AND,
            group_id="GROUP_CASE_F",
        ),
        make_edge((action,), (step,), ACTAHRelationType.ENABLES),
        make_edge((step,), (certificate,), ACTAHRelationType.DEPENDS_ON),
        make_edge((certificate,), (release,), ACTAHRelationType.DEPENDS_ON),
    )
    graph = make_graph((rule, state, action, step, certificate, release), edges)
    assert graph.validate().is_valid


def test_case_g_unknown_hard_dependency_is_not_complete():
    rule = make_node(
        ACTAHNodeType.RULE,
        "RULE_G",
        status=AssuranceStatus.UNKNOWN,
        hard=True,
    )
    action = make_node(ACTAHNodeType.ACTION, "ACT_TEST", hard=True)
    edge = make_edge(
        (rule,),
        (action,),
        ACTAHRelationType.REQUIRES,
        status=AssuranceStatus.UNKNOWN,
        hard=True,
    )
    graph = make_graph(
        (rule, action),
        (edge,),
        completeness=GraphCompletenessStatus.INCOMPLETE,
    )
    assert graph.validate().is_valid
    assert graph.graph_completeness_status is GraphCompletenessStatus.INCOMPLETE


def test_case_h_conflicted_evidence_is_preserved():
    evidence = make_node(
        ACTAHNodeType.EVIDENCE,
        "EVID_H",
        status=AssuranceStatus.CONFLICTED,
    )
    action = make_node(ACTAHNodeType.ACTION, "ACT_TEST")
    edge = make_edge(
        (evidence,),
        (action,),
        ACTAHRelationType.CONTRADICTS,
        status=AssuranceStatus.CONFLICTED,
    )
    graph = make_graph((evidence, action), (edge,))
    assert graph.validate().is_valid
    assert evidence.status is AssuranceStatus.CONFLICTED


@pytest.mark.parametrize("case", range(16))
def test_small_exhaustive_status_pairs_never_upgrade_unknown_or_conflict(case):
    statuses = list(AssuranceStatus)
    left_status = statuses[case // 4]
    edge_status = statuses[case % 4]
    rule = make_node(ACTAHNodeType.RULE, f"RULE_EX_{case}", status=left_status)
    action = make_node(ACTAHNodeType.ACTION, "ACT_TEST")
    edge = make_edge(
        (rule,),
        (action,),
        ACTAHRelationType.SUPPORTS,
        status=edge_status,
    )
    completeness = (
        GraphCompletenessStatus.INCOMPLETE
        if left_status is not AssuranceStatus.VALID
        or edge_status is not AssuranceStatus.VALID
        else GraphCompletenessStatus.COMPLETE
    )
    graph = make_graph((rule, action), (edge,), completeness=completeness)
    assert graph.get_node(rule.node_id).status is left_status
    assert graph.get_hyperedge(edge.hyperedge_id).status is edge_status
