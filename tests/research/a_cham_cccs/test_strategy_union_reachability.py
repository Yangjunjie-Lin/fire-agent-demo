from fire_agent_demo.research.a_cham_cccs.enums import MoveKind, Owner
from fire_agent_demo.research.a_cham_cccs.oracle.differential import (
    compare_reference_to_oracle,
)

from .conftest import certificate_fixture, one_move_program, rule_for


def test_strategy_union_fixed_point_matches_bounded_source_context_union():
    policy = one_move_program(
        "policy-context", MoveKind.PUBLIC_POLICY_REQUEST, Owner.POLICY, "request"
    )
    environment = one_move_program(
        "legal-context",
        MoveKind.LEGAL_ENVIRONMENT_INPUT,
        Owner.ENVIRONMENT_ASSUMPTION,
        "legal",
    )
    outcome = one_move_program(
        "outcome-context",
        MoveKind.UNCONTROLLABLE_OUTCOME,
        Owner.UNCONTROLLABLE_OUTCOME,
        "outcome",
    )
    programs = (policy, environment, outcome)
    rules = tuple(rule_for(item.transitions[0]) for item in programs)
    report = compare_reference_to_oracle(
        programs=programs,
        initial_certificate=certificate_fixture(),
        rules=rules,
    )
    assert report.exact, report
    assert report.reference_state_count == report.oracle_state_count


def test_quiescent_cycle_remains_finite_under_saturated_certificate_history():
    quiescent = one_move_program(
        "temporary", MoveKind.QUIESCENCE, Owner.SYSTEM, "wait"
    )
    transition = quiescent.transitions[0]
    transition = type(transition)(
        transition.transition_id,
        "start",
        "start",
        transition.owner,
        transition.move_kind,
        transition.phase,
        transition.outcome_class,
        transition.public_observation,
        transition.normative_effect_type,
        transition.target_type,
    )
    quiescent = type(quiescent)(
        context_id="quiescent-context",
        states=(quiescent.states[0],),
        initial_state="start",
        resources=(),
        transitions=(transition,),
    )
    report = compare_reference_to_oracle(
        programs=(quiescent,),
        initial_certificate=certificate_fixture(),
        rules=(rule_for(transition),),
    )
    assert report.exact, report
    assert report.oracle_state_count == 4
