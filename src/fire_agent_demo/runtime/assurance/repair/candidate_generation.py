"""Bounded optional LLM proposal boundary with no safety authority."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, Sequence


@dataclass(frozen=True, slots=True)
class LLMCandidateRequest:
    allowed_action_ids: tuple[str, ...]
    mutable_step_ids: tuple[str, ...]
    hard_constraints: tuple[dict[str, Any], ...]
    current_state: dict[str, Any]
    affected_obligations: tuple[str, ...]
    max_candidates: int


class LLMCandidateProposer(Protocol):
    """Agent-Brain-owned proposal only; callers must verify every output."""

    name: str
    version: str

    def propose(self, request: LLMCandidateRequest) -> Sequence[Sequence[str]]: ...


class DisabledLLMCandidateProposer:
    name = "disabled"
    version = "0"

    def propose(self, request: LLMCandidateRequest) -> Sequence[Sequence[str]]:
        del request
        return ()


class FakeLLMCandidateProposer:
    """Deterministic test stub. Invalid IDs remain visible for rejection tests."""

    name = "fake_agent_brain_candidate_proposer"
    version = "1.0.0"

    def __init__(self, candidates: Sequence[Sequence[str]]):
        self.candidates = tuple(
            tuple(str(item) for item in candidate) for candidate in candidates
        )

    def propose(self, request: LLMCandidateRequest) -> Sequence[Sequence[str]]:
        del request
        return self.candidates


def validate_llm_candidates(
    candidates: Sequence[Sequence[str]],
    *,
    allowed_action_ids: Sequence[str],
    max_candidates: int,
) -> tuple[tuple[str, ...], ...]:
    allowed = set(allowed_action_ids)
    valid: list[tuple[str, ...]] = []
    seen: set[tuple[str, ...]] = set()
    for raw in candidates[:max_candidates]:
        if not isinstance(raw, (list, tuple)):
            continue
        candidate = tuple(str(item) for item in raw)
        if (
            not candidate
            or len(candidate) != len(set(candidate))
            or not set(candidate).issubset(allowed)
        ):
            continue
        if candidate not in seen:
            seen.add(candidate)
            valid.append(candidate)
    return tuple(valid)


__all__ = [
    "DisabledLLMCandidateProposer",
    "FakeLLMCandidateProposer",
    "LLMCandidateProposer",
    "LLMCandidateRequest",
    "validate_llm_candidates",
]
