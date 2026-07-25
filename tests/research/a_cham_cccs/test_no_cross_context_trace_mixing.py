from collections import defaultdict, deque

from fire_agent_demo.research.a_cham_cccs.certificate.features import (
    extract_certificate_features,
)
from fire_agent_demo.research.a_cham_cccs.context.compiler import compile_context
from fire_agent_demo.research.a_cham_cccs.enums import MoveKind, Owner
from fire_agent_demo.research.a_cham_cccs.open_product.reachability import (
    reachable_move_traces,
)
from fire_agent_demo.research.a_cham_cccs.open_product.transitions import build_open_product

from .conftest import certificate_fixture, one_move_program, rule_for


def _erased_traces(product, max_depth):
    """Deliberately unsound ablation that drops context and resource coordinates."""

    outgoing = defaultdict(list)
    for edge in product.transitions:
        outgoing[edge.source.certificate_class].append(
            (edge.edge_key.move_schema.value, edge.target.certificate_class)
        )
    initial = {item.certificate_class for item in product.initial_states}
    queue = deque((item, ()) for item in initial)
    traces = {()}
    while queue:
        state, trace = queue.popleft()
        if len(trace) == max_depth:
            continue
        for move, target in outgoing[state]:
            next_trace = (*trace, move)
            traces.add(next_trace)
            queue.append((target, next_trace))
    return traces


def test_context_key_blocks_trace_spliced_from_two_different_contexts():
    k1 = one_move_program("K1", MoveKind.REPAIR, Owner.SYSTEM, "a")
    k2 = one_move_program("K2", MoveKind.CLOSE, Owner.SYSTEM, "b")
    certificate = certificate_fixture()
    product = build_open_product(
        (compile_context(k1), compile_context(k2)),
        extract_certificate_features(certificate),
        (rule_for(k1.transitions[0]), rule_for(k2.transitions[0])),
    )
    spliced = (MoveKind.REPAIR.value, MoveKind.CLOSE.value)
    assert spliced not in reachable_move_traces(product, max_depth=2)
    assert spliced in _erased_traces(product, max_depth=2)

