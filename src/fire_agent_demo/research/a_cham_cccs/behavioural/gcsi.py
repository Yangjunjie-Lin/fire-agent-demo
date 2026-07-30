"""Fibred Markov validation for a declared GCSI quotient."""

from __future__ import annotations

from collections import defaultdict
from itertools import combinations

from .contracts import FibredMarkovCounterexample, FibredMarkovResult, GCSI


def _outgoing_by_move(rfec: object) -> dict[object, dict[object, list[object]]]:
    outgoing: dict[object, dict[object, list[object]]] = defaultdict(lambda: defaultdict(list))
    for edge in getattr(rfec, "transitions"):
        outgoing[edge.source][edge.step.move].append(edge)
    return outgoing


def check_fibred_markov_condition(gcsi: GCSI, rfec: object) -> FibredMarkovResult:
    """Return every explicit fibre mismatch; this function never refines GCSI."""

    outgoing = _outgoing_by_move(rfec)
    state_to_class = {
        representative: gcsi_state
        for gcsi_state, representatives in gcsi.fibres.items()
        for representative in representatives
    }
    counterexamples = []
    for gcsi_state, fibre in gcsi.fibres.items():
        for left, right in combinations(sorted(fibre, key=repr), 2):
            moves = set(outgoing[left]) | set(outgoing[right])
            for move in sorted(moves):
                left_edges = outgoing[left].get(move, [])
                right_edges = outgoing[right].get(move, [])
                left_targets = tuple(sorted({state_to_class[item.target] for item in left_edges}, key=repr))
                right_targets = tuple(sorted({state_to_class[item.target] for item in right_edges}, key=repr))
                left_observations = {item.step.observation for item in left_edges}
                right_observations = {item.step.observation for item in right_edges}
                same = (
                    bool(left_edges) == bool(right_edges)
                    and left_observations == right_observations
                    and left_targets == right_targets
                )
                if not same:
                    counterexamples.append(
                        FibredMarkovCounterexample(
                            gcsi_state=gcsi_state,
                            representative_1=left,
                            representative_2=right,
                            edge_key=move.edge_key,
                            enabledness_1=bool(left_edges),
                            enabledness_2=bool(right_edges),
                            observation_1=min(left_observations, key=repr) if left_observations else None,
                            observation_2=min(right_observations, key=repr) if right_observations else None,
                            target_class_1=left_targets,
                            target_class_2=right_targets,
                        )
                    )
    return FibredMarkovResult(valid=not counterexamples, counterexamples=tuple(counterexamples))


CheckFibredMarkovCondition = check_fibred_markov_condition

__all__ = ["CheckFibredMarkovCondition", "check_fibred_markov_condition"]
