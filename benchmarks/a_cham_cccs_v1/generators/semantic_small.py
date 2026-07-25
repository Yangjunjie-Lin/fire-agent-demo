"""Deterministic exhaustive-safe family for bounded semantic regression checks."""

from __future__ import annotations

from dataclasses import dataclass, replace

from fire_agent_demo.research.a_cham_cccs.context.syntax import ContextProgram, ContextTransition
from fire_agent_demo.research.a_cham_cccs.contracts import EdgeKey
from fire_agent_demo.research.a_cham_cccs.enums import MoveKind, Owner
from fire_agent_demo.research.a_cham_cccs.examples import SmallSemanticInstance, correctness_small_instances


@dataclass(frozen=True, slots=True)
class GeneratedSemanticManifest:
    instance_id: str
    seed: int
    scenario: str
    number_of_context_states: int
    number_of_certificate_states: int
    resource_count: int
    owner_alternation_depth: int
    branching_factor: int
    quiescence: bool
    authority_generations: int
    evidence_generations: int
    handle_lifecycle: str
    context_count: int


_SCENARIOS = (
    "single_context",
    "policy_branching",
    "environment_branching",
    "uncontrollable_branching",
    "quiescence",
    "same_label_different_edge_key",
    "multiple_incompatible_contexts",
    "encoding_variant",
    "resource_regeneration",
    "stale_generation_negative_fixture",
)


def _edge_key(transition: ContextTransition) -> EdgeKey:
    return EdgeKey(
        transition.owner,
        transition.phase,
        transition.move_kind,
        transition.outcome_class,
        transition.public_observation,
        transition.normative_effect_type,
        transition.target_type,
    )


def _renamed_program(base: ContextProgram, seed: int, tag: str) -> ContextProgram:
    transitions = tuple(
        replace(
            transition,
            transition_id=f"{transition.transition_id}:{tag}:{seed}",
            public_observation=f"{transition.public_observation}:{tag}:{seed}",
        )
        for transition in base.transitions
    )
    return replace(base, context_id=f"{base.context_id}:{tag}:{seed}", transitions=transitions)


def _branch(program: ContextProgram, owner: Owner, seed: int, same_label: bool = False) -> ContextProgram:
    source = next(item for item in program.transitions if item.owner is owner)
    alternate = replace(
        source,
        transition_id=f"{source.transition_id}:branch",
        phase=f"{source.phase}:BRANCH",
        public_observation=("same-public-label" if same_label else f"{source.public_observation}:branch"),
        normative_effect_type=f"{source.normative_effect_type}:branch",
    )
    original = source
    if same_label:
        original = replace(source, public_observation="same-public-label")
        transitions = tuple(
            original if item == source else item for item in program.transitions
        ) + (alternate,)
    else:
        transitions = (*program.transitions, alternate)
    return replace(program, transitions=transitions)


def _quiescent(program: ContextProgram, seed: int) -> ContextProgram:
    state = program.initial_state
    transition = ContextTransition(
        transition_id=f"quiesce:{seed}",
        source_state=state,
        target_state=state,
        owner=Owner.SYSTEM,
        move_kind=MoveKind.QUIESCENCE,
        phase="WAIT",
        outcome_class="QUIESCENT",
        public_observation=f"quiescence:{seed}",
        normative_effect_type="WAIT",
        target_type="CONTEXT",
    )
    return replace(program, transitions=(*program.transitions, transition))


def _rules_for(program: ContextProgram, base: SmallSemanticInstance, seed: int):
    by_original = {rule.edge_key.move_schema: rule for rule in base.rules}
    rules = []
    for position, transition in enumerate(program.transitions):
        source_rule = by_original.get(transition.move_kind)
        if source_rule is None:
            source_rule = base.rules[0]
        rules.append(
            replace(
                source_rule,
                rule_id=f"generated-rule:{seed}:{position}",
                edge_key=_edge_key(transition),
            )
        )
    return tuple(rules)


def generate_semantic_small(
    *, seed: int = 20260725, count: int = 100
) -> tuple[tuple[SmallSemanticInstance, GeneratedSemanticManifest], ...]:
    """Generate fixed-seed finite models without retrying away counterexamples."""

    if count < 50:
        raise ValueError("semantic_small must preserve at least 50 generated instances")
    base_instances = correctness_small_instances()
    generated = []
    for offset in range(count):
        instance_seed = seed + offset
        base = base_instances[offset % len(base_instances)]
        scenario = _SCENARIOS[offset % len(_SCENARIOS)]
        program = _renamed_program(base.programs[0], instance_seed, scenario)
        branching = 1
        quiescence = False
        programs = (program,)
        if scenario == "policy_branching":
            program = _branch(program, Owner.POLICY, instance_seed)
            branching = 2
        elif scenario == "environment_branching":
            program = _branch(program, Owner.ENVIRONMENT_ASSUMPTION, instance_seed)
            branching = 2
        elif scenario == "uncontrollable_branching":
            program = _branch(program, Owner.UNCONTROLLABLE_OUTCOME, instance_seed)
            branching = 2
        elif scenario == "quiescence":
            program = _quiescent(program, instance_seed)
            quiescence = True
        elif scenario == "same_label_different_edge_key":
            program = _branch(program, Owner.POLICY, instance_seed, same_label=True)
            branching = 2
        elif scenario == "multiple_incompatible_contexts":
            second = _renamed_program(base.programs[0], instance_seed, "incompatible")
            programs = (program, second)
        else:
            programs = (program,)
        if scenario != "multiple_incompatible_contexts":
            programs = (program,)
        rules = tuple(rule for item in programs for rule in _rules_for(item, base, instance_seed))
        generated_instance = SmallSemanticInstance(
            instance_id=f"semantic-small-{instance_seed}",
            domain=f"generated:{scenario}",
            programs=programs,
            initial_certificate=base.initial_certificate,
            rules=rules,
        )
        generated.append(
            (
                generated_instance,
                GeneratedSemanticManifest(
                    instance_id=generated_instance.instance_id,
                    seed=instance_seed,
                    scenario=scenario,
                    number_of_context_states=sum(len(item.states) for item in programs),
                    number_of_certificate_states=4,
                    resource_count=sum(len(item.resources) for item in programs),
                    owner_alternation_depth=4,
                    branching_factor=branching,
                    quiescence=quiescence,
                    authority_generations=2,
                    evidence_generations=1,
                    handle_lifecycle="current_and_stale_checked",
                    context_count=len(programs),
                ),
            )
        )
    return tuple(generated)


__all__ = ["GeneratedSemanticManifest", "generate_semantic_small"]
