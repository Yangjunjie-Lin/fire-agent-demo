import json
from dataclasses import replace

from fire_agent_demo.runtime.assurance.pcf import (
    canonical_pcf_hash,
    canonicalize_pcf,
    compile_explicit_pcf,
)
from fire_agent_demo.runtime.assurance.pcf.serialization import frontier_from_json

from .conftest import make_graph, make_history, selection_for


def test_dict_and_nonsemantic_list_order_do_not_change_hash(history, frontier):
    state = {"alarm": False, "temperature": 30}
    interface = replace(
        history.environment_interface,
        future_readable_fields=tuple(reversed(history.environment_interface.future_readable_fields)),
    )
    reordered = replace(history, current_observable_state=state, environment_interface=interface)
    assert compile_explicit_pcf(reordered, selection_for(reordered)).canonical_hash == frontier.canonical_hash


def test_alpha_renaming_and_temporary_node_ids_are_ignored():
    left = make_history(graph=make_graph(first_id="tmp_1", second_id="tmp_2", variable="x"))
    right = make_history(graph=make_graph(first_id="scratch_a", second_id="scratch_b", variable="renamed"))
    assert compile_explicit_pcf(left, selection_for(left)).canonical_hash == compile_explicit_pcf(right, selection_for(right)).canonical_hash


def test_serialization_whitespace_and_repeated_canonicalization_are_invariant(frontier):
    pretty = json.dumps(frontier.to_dict(), indent=4)
    restored = frontier_from_json(pretty)
    assert restored.canonical_hash == frontier.canonical_hash
    first = canonicalize_pcf(frontier)
    assert canonicalize_pcf(first) == first
    assert canonical_pcf_hash(first) == frontier.canonical_hash
