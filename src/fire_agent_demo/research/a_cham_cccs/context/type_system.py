"""Static and bounded whole-strategy checks for L_Ctx^FRPC."""

from __future__ import annotations

from collections import defaultdict, deque

from ..enums import MoveKind, Owner
from ..errors import ContextTypeError
from .arena import ResourceCell, ResourceState
from .syntax import ContextProgram, ContextTransition, ResourceRef


_OWNER_FOR_MOVE = {
    MoveKind.PUBLIC_POLICY_REQUEST: Owner.POLICY,
    MoveKind.LEGAL_ENVIRONMENT_INPUT: Owner.ENVIRONMENT_ASSUMPTION,
    MoveKind.UNCONTROLLABLE_OUTCOME: Owner.UNCONTROLLABLE_OUTCOME,
    MoveKind.REPAIR: Owner.SYSTEM,
    MoveKind.ABORT: Owner.SYSTEM,
    MoveKind.CLOSE: Owner.SYSTEM,
    MoveKind.QUIESCENCE: Owner.SYSTEM,
}


def initial_resource_state(program: ContextProgram) -> ResourceState:
    return tuple(
        sorted(
            (
                ResourceCell(
                    resource_id=item.resource_id,
                    kind=item.kind,
                    generation=item.initial_generation,
                    available=item.initially_available,
                )
                for item in program.resources
            ),
            key=lambda item: item.resource_id,
        )
    )


def _resource_map(state: ResourceState) -> dict[str, ResourceCell]:
    return {item.resource_id: item for item in state}


def resource_effect(
    state: ResourceState, transition: ContextTransition
) -> ResourceState | None:
    """Type-system evaluator, kept separate from compiler and source interpreter."""

    cells = _resource_map(state)
    for ref in transition.consumes:
        cell = cells[ref.resource_id]
        if not cell.available or cell.generation != ref.generation:
            return None
    for ref in transition.produces:
        cell = cells[ref.resource_id]
        consumed = next(
            (item for item in transition.consumes if item.resource_id == ref.resource_id), None
        )
        if consumed is None:
            if cell.available or ref.generation != cell.generation:
                return None
        elif ref.generation != consumed.generation + 1:
            return None
    for ref in transition.consumes:
        cell = cells[ref.resource_id]
        cells[ref.resource_id] = ResourceCell(
            cell.resource_id, cell.kind, cell.generation, False
        )
    for ref in transition.produces:
        cell = cells[ref.resource_id]
        cells[ref.resource_id] = ResourceCell(
            cell.resource_id, cell.kind, ref.generation, True
        )
    return tuple(sorted(cells.values(), key=lambda item: item.resource_id))


def _check_structure(program: ContextProgram) -> None:
    states = {item.state_id: item for item in program.states}
    resources = {item.resource_id: item for item in program.resources}
    for transition in program.transitions:
        if transition.source_state not in states or transition.target_state not in states:
            raise ContextTypeError(
                f"transition {transition.transition_id} references an undeclared control state"
            )
        if transition.owner is not _OWNER_FOR_MOVE[transition.move_kind]:
            raise ContextTypeError(
                f"transition {transition.transition_id} has owner incompatible with its move"
            )
        refs = (*transition.consumes, *transition.produces)
        if any(ref.resource_id not in resources for ref in refs):
            raise ContextTypeError(
                f"transition {transition.transition_id} references an undeclared resource"
            )
        consumed_by_id = {item.resource_id: item for item in transition.consumes}
        for produced in transition.produces:
            consumed = consumed_by_id.get(produced.resource_id)
            if consumed is not None and produced.generation != consumed.generation + 1:
                raise ContextTypeError(
                    f"transition {transition.transition_id} reuses a resource generation"
                )
        if transition.move_kind is MoveKind.QUIESCENCE and (
            transition.source_state != transition.target_state
            or transition.consumes
            or transition.produces
        ):
            raise ContextTypeError("quiescence must be a resource-preserving self-loop")

    groups: dict[tuple[str, str], list[ContextTransition]] = defaultdict(list)
    for transition in program.transitions:
        if transition.parallel_group is not None:
            groups[(transition.source_state, transition.parallel_group)].append(transition)
    for (source, group), transitions in groups.items():
        seen: set[ResourceRef] = set()
        for transition in transitions:
            overlap = seen & set(transition.consumes)
            if overlap:
                raise ContextTypeError(
                    f"parallel group {group} at {source} duplicates linear consumption: "
                    f"{sorted(overlap)}"
                )
            seen.update(transition.consumes)


def check_context_program(program: ContextProgram) -> None:
    """Reject non-total resource guards over the complete reachable strategy."""

    _check_structure(program)
    outgoing: dict[str, list[ContextTransition]] = defaultdict(list)
    for transition in program.transitions:
        outgoing[transition.source_state].append(transition)
    initial = (program.initial_state, initial_resource_state(program))
    queue = deque([initial])
    visited = {initial}
    while queue:
        control, resources = queue.popleft()
        for transition in outgoing[control]:
            target_resources = resource_effect(resources, transition)
            if target_resources is None:
                raise ContextTypeError(
                    "whole-strategy resource realisability failed for "
                    f"{transition.transition_id} at {control}"
                )
            target = (transition.target_state, target_resources)
            if target not in visited:
                visited.add(target)
                queue.append(target)


__all__ = ["check_context_program", "initial_resource_state", "resource_effect"]

