from __future__ import annotations

from types import SimpleNamespace

from fire_agent_demo.runtime.assurance.graph import (
    ACTAHNodeType,
    ACTAHRelationType,
    AssuranceStatus,
    LogicalOperator,
    ThresholdOperator,
    ThresholdSpec,
)
from fire_agent_demo.runtime.assurance.mode_selection import (
    AffectedSegmentDecomposer,
    AssuranceCutAnalyzer,
    AssuranceDominatorAnalyzer,
    ModeSelectionConfig,
)
from tests.assurance.actah_fixtures import make_edge, make_graph, make_node
from tests.assurance.mode_selection_fixtures import make_plan


def test_and_members_are_individual_critical_cuts_and_dominators():
    left = make_node(ACTAHNodeType.RULE, "RULE_LEFT", status=AssuranceStatus.INVALID)
    right = make_node(ACTAHNodeType.DYNAMIC_STATE, "STATE_RIGHT")
    target = make_node(ACTAHNodeType.ACTION, "ACT_TEST", hard=True)
    edge = make_edge(
        (left, right),
        (target,),
        ACTAHRelationType.SUPPORTS,
        operator=LogicalOperator.AND,
        group_id="GROUP_AND",
        hard=True,
    )
    graph = make_graph((left, right, target), (edge,))
    cuts = AssuranceCutAnalyzer().compute_cut_sets(
        graph=graph, target_ids=(target.node_id,)
    )
    assert cuts.analysis_complete
    assert {item.member_ids for item in cuts.targets[0].minimal_cut_sets} == {
        (left.node_id,),
        (right.node_id,),
    }
    assert {item.member_ids for item in cuts.critical_cut_hits} == {(left.node_id,)}
    dominators = AssuranceDominatorAnalyzer().analyze(
        graph=graph, targets=(target.node_id,)
    )
    assert set(dominators.targets[0].dominator_ids) == {
        left.node_id,
        right.node_id,
    }
    assert dominators.invalidated_critical_dominator_ids == (left.node_id,)


def test_or_alternatives_require_all_branches_for_a_cut_and_have_no_dominator():
    left = make_node(
        ACTAHNodeType.EVIDENCE, "EVID_LEFT", status=AssuranceStatus.INVALID
    )
    right = make_node(ACTAHNodeType.EVIDENCE, "EVID_RIGHT")
    target = make_node(ACTAHNodeType.ACTION, "ACT_TEST", hard=True)
    edge = make_edge(
        (left, right),
        (target,),
        ACTAHRelationType.SUPPORTS,
        operator=LogicalOperator.OR,
        group_id="GROUP_OR",
        hard=True,
    )
    graph = make_graph((left, right, target), (edge,))
    cuts = AssuranceCutAnalyzer().compute_cut_sets(
        graph=graph, target_ids=(target.node_id,)
    )
    assert [item.member_ids for item in cuts.targets[0].minimal_cut_sets] == [
        tuple(sorted((left.node_id, right.node_id)))
    ]
    assert not cuts.critical_cut_hits
    assert cuts.partially_hit_cut_sets
    dominators = AssuranceDominatorAnalyzer().analyze(
        graph=graph, targets=(target.node_id,)
    )
    assert not dominators.targets[0].dominator_ids


def test_bounded_cut_analysis_marks_result_incomplete_without_claiming_exactness():
    sources = tuple(
        make_node(ACTAHNodeType.RULE, f"RULE_{index}") for index in range(3)
    )
    target = make_node(ACTAHNodeType.ACTION, "ACT_TEST", hard=True)
    edge = make_edge(
        sources,
        (target,),
        ACTAHRelationType.SUPPORTS,
        operator=LogicalOperator.AND,
        group_id="GROUP_BOUNDED",
        hard=True,
    )
    graph = make_graph((*sources, target), (edge,))
    result = AssuranceCutAnalyzer(
        ModeSelectionConfig(max_cut_sets_per_target=1)
    ).compute_cut_sets(graph=graph, target_ids=(target.node_id,))
    assert not result.analysis_complete
    assert result.analysis_method == "BOUNDED_CONSERVATIVE"
    assert len(result.targets[0].minimal_cut_sets) == 1


def test_threshold_proof_analysis_is_conservative_and_never_claims_exactness():
    sources = tuple(
        make_node(ACTAHNodeType.DYNAMIC_STATE, f"STATE_{index}") for index in range(2)
    )
    target = make_node(ACTAHNodeType.ACTION, "ACT_TEST", hard=True)
    threshold = ThresholdSpec(
        field="temperature",
        operator=ThresholdOperator.LTE,
        expected_value=60,
        unit="celsius",
        aggregation="MAX",
        minimum_count=None,
        window_seconds=60,
    )
    edge = make_edge(
        sources,
        (target,),
        ACTAHRelationType.SUPPORTS,
        operator=LogicalOperator.THRESHOLD,
        threshold=threshold,
        group_id="GROUP_THRESHOLD",
        hard=True,
    )
    graph = make_graph((*sources, target), (edge,))
    cuts = AssuranceCutAnalyzer().compute_cut_sets(
        graph=graph, target_ids=(target.node_id,)
    )
    dominators = AssuranceDominatorAnalyzer().analyze(
        graph=graph, targets=(target.node_id,)
    )
    assert not cuts.analysis_complete
    assert cuts.analysis_method == "BOUNDED_CONSERVATIVE"
    assert not dominators.analysis_complete
    assert dominators.analysis_method == "BOUNDED_CONSERVATIVE"


def test_provenance_and_event_nodes_are_not_assurance_dominators():
    event = make_node(ACTAHNodeType.EVENT, "EVENT_1")
    target = make_node(ACTAHNodeType.ACTION, "ACT_TEST", hard=True)
    edge = make_edge((event,), (target,), ACTAHRelationType.ENABLES)
    graph = make_graph((event, target), (edge,))
    result = AssuranceDominatorAnalyzer().analyze(
        graph=graph, targets=(target.node_id,)
    )
    assert result.targets[0].dominator_ids == ()


def _propagation(*, affected: tuple[str, ...], downstream: tuple[str, ...] = ()):
    return SimpleNamespace(
        affected_plan_step_ids=affected,
        affected_downstream_step_ids=downstream,
        invalidated_obligation_ids=(),
        unknown_obligation_ids=(),
        conflicted_obligation_ids=(),
    )


def test_segment_decomposition_uses_dependencies_not_adjacent_ordinals():
    plan = make_plan(
        [
            {
                "step_id": "S0",
                "ordinal": 0,
                "action_id": "A0",
                "predecessor_step_ids": [],
                "dependency_step_ids": [],
            },
            {
                "step_id": "S1",
                "ordinal": 1,
                "action_id": "A1",
                "predecessor_step_ids": ["S0"],
                "dependency_step_ids": [],
            },
            {
                "step_id": "S2",
                "ordinal": 2,
                "action_id": "A2",
                "predecessor_step_ids": [],
                "dependency_step_ids": [],
            },
            {
                "step_id": "S3",
                "ordinal": 3,
                "action_id": "A3",
                "predecessor_step_ids": ["S1"],
                "dependency_step_ids": [],
            },
        ]
    )
    analysis = AffectedSegmentDecomposer().analyze(
        plan_version=plan,
        propagation_result=_propagation(affected=("S1", "S2"), downstream=("S3",)),
    )
    assert analysis.analysis_complete
    assert len(analysis.segments) == 2
    assert analysis.segments[0].member_steps == ("S1", "S3")
    assert analysis.segments[1].member_steps == ("S2",)


def test_segment_cycle_is_rejected_fail_closed():
    plan = make_plan(
        [
            {
                "step_id": "S0",
                "ordinal": 0,
                "action_id": "A0",
                "predecessor_step_ids": ["S1"],
                "dependency_step_ids": [],
            },
            {
                "step_id": "S1",
                "ordinal": 1,
                "action_id": "A1",
                "predecessor_step_ids": ["S0"],
                "dependency_step_ids": [],
            },
        ]
    )
    analysis = AffectedSegmentDecomposer().analyze(
        plan_version=plan,
        propagation_result=_propagation(affected=("S0",)),
    )
    assert analysis.cycle_detected
    assert not analysis.analysis_complete
    assert analysis.reason_codes == ("ANALYSIS_INCOMPLETE",)
