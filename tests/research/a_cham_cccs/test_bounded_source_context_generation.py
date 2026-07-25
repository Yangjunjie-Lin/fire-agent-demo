from fire_agent_demo.research.a_cham_cccs.behavioural.context_generator import generate_source_contexts
from fire_agent_demo.research.a_cham_cccs.context.type_system import check_context_program


def test_bounded_context_generator_is_deterministic_well_typed_source_syntax():
    first = generate_source_contexts()
    second = generate_source_contexts()
    assert first == second
    assert len(first) >= 20
    for context in first:
        check_context_program(context.program)
        assert len(context.program.states) <= 4
