"""Source realisation status for finite CART distinguishing witnesses."""

from __future__ import annotations

from dataclasses import dataclass, replace

from ..context.strategies import execute_source_context
from ..context.type_system import check_context_program
from .contracts import DistinguishingWitness
from .testing import ContextEquivalenceResult


@dataclass(frozen=True, slots=True)
class DistinguishingContextRealisation:
    witness: DistinguishingWitness
    context_id: str | None
    status: str


def realise_distinguishing_context(
    witness: DistinguishingWitness,
    testing_result: ContextEquivalenceResult,
) -> DistinguishingContextRealisation:
    """Only call a witness source-realised after an actual source test diverges."""

    context = testing_result.distinguishing_context
    if not testing_result.equivalent and context is not None:
        check_context_program(context.program)
        execute_source_context(context.program)
        return DistinguishingContextRealisation(
            witness=replace(witness, realisation_status="SOURCE_REALISED_WITNESS"),
            context_id=context.context_id,
            status="SOURCE_REALISED_WITNESS",
        )
    return DistinguishingContextRealisation(
        witness=witness,
        context_id=None,
        status="ARENA_ONLY_WITNESS",
    )


RealiseDistinguishingContext = realise_distinguishing_context

__all__ = [
    "DistinguishingContextRealisation",
    "RealiseDistinguishingContext",
    "realise_distinguishing_context",
]
