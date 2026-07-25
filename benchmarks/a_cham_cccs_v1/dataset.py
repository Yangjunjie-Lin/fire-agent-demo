"""Dataset construction with oracle-only Gold generation."""

from __future__ import annotations

from fire_agent_demo.research.a_cham_cccs.examples import correctness_small_instances
from fire_agent_demo.research.a_cham_cccs.oracle.exhaustive import ExhaustiveGlobalOracle

from .contracts import BenchmarkCase, OracleGold
from .semantics import relation_digest


def build_correctness_small() -> tuple[BenchmarkCase, ...]:
    cases = []
    for instance in correctness_small_instances():
        oracle = ExhaustiveGlobalOracle(
            programs=instance.programs,
            initial_certificate=instance.initial_certificate,
            rules=instance.rules,
        ).run()
        cases.append(
            BenchmarkCase(
                method_input=instance,
                gold=OracleGold(
                    state_count=len(oracle.projected_states),
                    transition_count=len(oracle.projected_transitions),
                    state_digest=relation_digest(oracle.projected_states),
                    transition_digest=relation_digest(oracle.projected_transitions),
                ),
            )
        )
    return tuple(cases)


__all__ = ["build_correctness_small"]

