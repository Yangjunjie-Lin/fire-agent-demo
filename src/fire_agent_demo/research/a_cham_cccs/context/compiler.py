"""CompileContext: L_Ctx^FRPC -> A_S^ctx."""

from __future__ import annotations

from collections import defaultdict, deque

from ..contracts import EdgeKey
from ..errors import ContextTypeError
from .arena import ArenaState, ArenaTransition, ContextArena, ResourceCell, ResourceState
from .syntax import ContextProgram, ContextTransition
from .type_system import check_context_program, initial_resource_state


def _compiler_effect(
    resources: ResourceState, transition: ContextTransition
) -> ResourceState:
    """Compiler-local effect implementation, intentionally independent of the interpreter."""

    cells = {item.resource_id: item for item in resources}
    for ref in transition.consumes:
        cell = cells[ref.resource_id]
        if not cell.available or cell.generation != ref.generation:
            raise ContextTypeError(f"disabled resource input on {transition.transition_id}")
        cells[ref.resource_id] = ResourceCell(
            cell.resource_id, cell.kind, cell.generation, False
        )
    for ref in transition.produces:
        cell = cells[ref.resource_id]
        consumed = any(item.resource_id == ref.resource_id for item in transition.consumes)
        if (not consumed and cell.available) or (
            consumed and ref.generation != cell.generation + 1
        ):
            raise ContextTypeError(f"invalid resource output on {transition.transition_id}")
        cells[ref.resource_id] = ResourceCell(
            cell.resource_id, cell.kind, ref.generation, True
        )
    return tuple(sorted(cells.values(), key=lambda item: item.resource_id))


def compile_context(program: ContextProgram) -> ContextArena:
    check_context_program(program)
    outgoing: dict[str, list[ContextTransition]] = defaultdict(list)
    for transition in program.transitions:
        outgoing[transition.source_state].append(transition)
    initial = ArenaState(program.context_id, program.initial_state, initial_resource_state(program))
    queue = deque([initial])
    states = {initial}
    edges: set[ArenaTransition] = set()
    while queue:
        source = queue.popleft()
        for transition in sorted(outgoing[source.control_state], key=lambda item: item.transition_id):
            target = ArenaState(
                context_id=program.context_id,
                control_state=transition.target_state,
                resources=_compiler_effect(source.resources, transition),
            )
            edge = ArenaTransition(
                transition_id=transition.transition_id,
                source=source,
                target=target,
                edge_key=EdgeKey(
                    owner=transition.owner,
                    phase=transition.phase,
                    move_schema=transition.move_kind,
                    outcome_class=transition.outcome_class,
                    public_observation=transition.public_observation,
                    normative_effect_type=transition.normative_effect_type,
                    target_type=transition.target_type,
                ),
                payload=transition.payload,
                consumes=transition.consumes,
                produces=transition.produces,
                parallel_group=transition.parallel_group,
            )
            edges.add(edge)
            if target not in states:
                states.add(target)
                queue.append(target)
    return ContextArena(
        context_id=program.context_id,
        initial_state=initial,
        states=tuple(sorted(states)),
        transitions=tuple(
            sorted(edges, key=lambda item: (item.transition_id, item.source, item.target))
        ),
        resource_declarations=program.resources,
    )


__all__ = ["compile_context"]

