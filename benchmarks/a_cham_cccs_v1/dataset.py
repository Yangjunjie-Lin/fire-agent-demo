"""Dataset construction with oracle-only Gold generation."""

from __future__ import annotations

from fire_agent_demo.research.a_cham_cccs.examples import (
    SmallSemanticInstance,
    correctness_small_instances,
)
from fire_agent_demo.research.a_cham_cccs.oracle.exhaustive import ExhaustiveGlobalOracle
from fire_agent_demo.research.a_cham_cccs.oracle.observation_projection import (
    project_concrete_configuration,
    project_concrete_transition,
)
from .generators.semantic_small import GeneratedSemanticManifest, generate_semantic_small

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
                    state_count=len(oracle.concrete_states),
                    transition_count=len(oracle.concrete_transitions),
                    state_digest=relation_digest(
                        project_concrete_configuration(item)
                        for item in oracle.concrete_states
                    ),
                    transition_digest=relation_digest(
                        project_concrete_transition(item)
                        for item in oracle.concrete_transitions
                    ),
                ),
            )
        )
    return tuple(cases)


def build_behavioural_small() -> tuple[tuple[SmallSemanticInstance, GeneratedSemanticManifest], ...]:
    return generate_semantic_small(count=50)


def build_behavioural_adversarial() -> tuple[tuple[SmallSemanticInstance, GeneratedSemanticManifest], ...]:
    generated = generate_semantic_small(count=50)
    adversarial = {
        "policy_branching",
        "environment_branching",
        "uncontrollable_branching",
        "quiescence",
        "same_label_different_edge_key",
        "multiple_incompatible_contexts",
        "resource_regeneration",
        "stale_generation_negative_fixture",
    }
    return tuple(item for item in generated if item[1].scenario in adversarial)


__all__ = [
    "build_behavioural_adversarial",
    "build_behavioural_small",
    "build_correctness_small",
]
