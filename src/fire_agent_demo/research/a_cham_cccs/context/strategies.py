"""Direct small-step execution of source contexts, independent of compilation."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from .arena import ResourceCell, ResourceState
from .syntax import ContextProgram, ContextTransition
from .type_system import check_context_program, initial_resource_state


@dataclass(frozen=True, slots=True, order=True)
class SourceConfiguration:
    context_id: str
    control_state: str
    resources: ResourceState


@dataclass(frozen=True, slots=True)
class SourceStep:
    transition: ContextTransition
    source: SourceConfiguration
    target: SourceConfiguration


@dataclass(frozen=True, slots=True)
class SourceExecution:
    initial: SourceConfiguration
    configurations: tuple[SourceConfiguration, ...]
    steps: tuple[SourceStep, ...]


def _interpreter_effect(
    resources: ResourceState, transition: ContextTransition
) -> ResourceState | None:
    cells = {item.resource_id: item for item in resources}
    for ref in transition.consumes:
        cell = cells.get(ref.resource_id)
        if cell is None or not cell.available or cell.generation != ref.generation:
            return None
    for ref in transition.produces:
        cell = cells.get(ref.resource_id)
        if cell is None:
            return None
        matching = tuple(
            item for item in transition.consumes if item.resource_id == ref.resource_id
        )
        if matching:
            if ref.generation != matching[0].generation + 1:
                return None
        elif cell.available or ref.generation != cell.generation:
            return None
    consumed_ids = {item.resource_id for item in transition.consumes}
    produced = {item.resource_id: item for item in transition.produces}
    result = []
    for cell in resources:
        if cell.resource_id in produced:
            result.append(
                ResourceCell(
                    cell.resource_id,
                    cell.kind,
                    produced[cell.resource_id].generation,
                    True,
                )
            )
        elif cell.resource_id in consumed_ids:
            result.append(ResourceCell(cell.resource_id, cell.kind, cell.generation, False))
        else:
            result.append(cell)
    return tuple(sorted(result, key=lambda item: item.resource_id))


def source_successors(
    program: ContextProgram, configuration: SourceConfiguration
) -> tuple[SourceStep, ...]:
    steps = []
    for transition in program.transitions:
        if transition.source_state != configuration.control_state:
            continue
        resources = _interpreter_effect(configuration.resources, transition)
        if resources is None:
            continue
        steps.append(
            SourceStep(
                transition=transition,
                source=configuration,
                target=SourceConfiguration(
                    program.context_id, transition.target_state, resources
                ),
            )
        )
    return tuple(sorted(steps, key=lambda item: item.transition.transition_id))


def execute_source_context(program: ContextProgram) -> SourceExecution:
    check_context_program(program)
    initial = SourceConfiguration(
        program.context_id, program.initial_state, initial_resource_state(program)
    )
    queue = deque([initial])
    configurations = {initial}
    steps: set[SourceStep] = set()
    while queue:
        source = queue.popleft()
        for step in source_successors(program, source):
            steps.add(step)
            if step.target not in configurations:
                configurations.add(step.target)
                queue.append(step.target)
    return SourceExecution(
        initial=initial,
        configurations=tuple(sorted(configurations)),
        steps=tuple(
            sorted(
                steps,
                key=lambda item: (
                    item.transition.transition_id,
                    item.source,
                    item.target,
                ),
            )
        ),
    )


__all__ = [
    "SourceConfiguration",
    "SourceExecution",
    "SourceStep",
    "execute_source_context",
    "source_successors",
]
