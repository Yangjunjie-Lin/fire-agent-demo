from __future__ import annotations

from fire_agent_demo.runtime.assurance.graph import (
    ACTAHNodeType,
    ACTAHRelationType,
    LogicalOperator,
    ThresholdOperator,
    ThresholdSpec,
)
from fire_agent_demo.runtime.assurance.mode_selection import (
    AssuranceCutAnalyzer,
    build_assurance_proof_projection,
)
from tests.assurance.actah_fixtures import make_edge, make_graph, make_node


def test_threshold_k_of_n_projection_is_exact_and_explicit():
    sources = tuple(make_node(ACTAHNodeType.EVIDENCE, f"EVID_{index}") for index in range(3))
    target = make_node(ACTAHNodeType.SAFETY_OBLIGATION, "SAFE_TARGET", hard=True)
    threshold = ThresholdSpec(
        field="status",
        operator=ThresholdOperator.COUNT_GTE,
        expected_value=2,
        unit=None,
        aggregation="COUNT",
        minimum_count=2,
        window_seconds=None,
    )
    edge = make_edge(
        sources,
        (target,),
        ACTAHRelationType.SUPPORTS,
        operator=LogicalOperator.THRESHOLD,
        threshold=threshold,
        group_id="THRESHOLD_2_OF_3",
        hard=True,
    )
    graph = make_graph((*sources, target), (edge,))
    projection = build_assurance_proof_projection(graph)
    assert any(item.kind == "LOGIC" and item.threshold_k == 2 for item in projection.nodes)
    cuts = AssuranceCutAnalyzer().compute_cut_sets(graph=graph, target_ids=(target.node_id,))
    assert cuts.analysis_complete
    assert {len(item.member_ids) for item in cuts.targets[0].minimal_cut_sets} == {2}


def test_backward_compatible_node_type_aliases_are_canonical():
    assert ACTAHNodeType.HITL_CONFIRMATION is ACTAHNodeType.HUMAN_CONFIRMATION
    assert ACTAHNodeType.DYNAMIC_EVENT is ACTAHNodeType.EVENT
