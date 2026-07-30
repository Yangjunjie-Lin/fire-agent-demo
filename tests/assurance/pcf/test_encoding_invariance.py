from dataclasses import replace

from fire_agent_demo.runtime.assurance.pcf import compile_explicit_pcf

from .conftest import make_graph, make_history, selection_for


def test_derivation_order_and_tseitin_names_are_encoding_invariant():
    graph_a = make_graph(variable="x")
    first_a = next(item for item in graph_a.nodes if item.node_type.value == "FACT")
    second_a = next(item for item in graph_a.nodes if item.node_type.value == "INFERENCE")
    graph_a = replace(
        graph_a,
        nodes=(second_a, replace(first_a, payload={
            "term": {"predicate": "safe", "arguments": ["x"]},
            "tseitin_variables": ["aux_7"],
            "clause": ["aux_7", "x"],
        }, local_variables=("x", "aux_7"))),
    )
    graph_b = make_graph(first_id="p200", second_id="p100", variable="subject")
    first_b = next(item for item in graph_b.nodes if item.node_type.value == "FACT")
    second_b = next(item for item in graph_b.nodes if item.node_type.value == "INFERENCE")
    graph_b = replace(
        graph_b,
        nodes=(replace(first_b, payload={
            "clause": ["helper_44", "subject"],
            "tseitin_variables": ["helper_44"],
            "term": {"arguments": ["subject"], "predicate": "safe"},
        }, local_variables=("helper_44", "subject")), second_b),
    )
    left = make_history(graph=graph_a)
    right = make_history(graph=graph_b)
    assert compile_explicit_pcf(left, selection_for(left)).canonical_hash == compile_explicit_pcf(right, selection_for(right)).canonical_hash
