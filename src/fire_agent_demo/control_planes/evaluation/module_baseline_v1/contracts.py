"""The only evaluation boundary exposed to external candidate producers.

This module intentionally has no imports from runtime stages.  A producer can
provide evidence and a proposal, but downstream assurance remains owned by the
main project.  Unknown actions fail closed and no gold-derived field is ever
inferred here.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Protocol, Sequence


class CandidateBoundaryError(ValueError):
    """Raised when a producer violates the controlled replacement contract."""


class CandidateDecisionProvider(Protocol):
    """Canonical provider contract for Track B.

    Implementations must return a :class:`CandidateDecision` for exactly the
    supplied case.  They must not receive annotations, gold, or downstream
    assurance state.
    """

    method_id: str

    def propose(self, case: Mapping[str, Any]) -> "CandidateDecision":
        ...


@dataclass(frozen=True)
class CandidateDecision:
    case_id: str
    actual_output: str
    candidate_actions: tuple[str, ...] = ()
    blocked_actions: tuple[str, ...] = ()
    retrieval_context: tuple[dict[str, Any], ...] = ()
    structured_prediction: Mapping[str, Any] = field(default_factory=dict)
    metadata: Mapping[str, Any] = field(default_factory=dict)


def _as_action_ids(values: Any, *, field_name: str) -> tuple[str, ...]:
    if values is None:
        return ()
    if not isinstance(values, (list, tuple)):
        raise CandidateBoundaryError(f"{field_name} must be a list of action IDs")
    result: list[str] = []
    for value in values:
        if isinstance(value, Mapping):
            value = value.get("action_id") or value.get("id")
        if not isinstance(value, str) or not value.strip():
            raise CandidateBoundaryError(f"{field_name} contains a non-text action ID")
        result.append(value.strip())
    return tuple(result)


def _contexts(value: Any) -> tuple[dict[str, Any], ...]:
    if value in (None, ""):
        return ()
    if not isinstance(value, (list, tuple)):
        raise CandidateBoundaryError("retrieval_context must be a list")
    output: list[dict[str, Any]] = []
    for index, item in enumerate(value, start=1):
        if isinstance(item, str):
            item = {"text": item}
        if not isinstance(item, Mapping) or not str(item.get("text") or item.get("content") or "").strip():
            raise CandidateBoundaryError(f"retrieval_context[{index}] requires text")
        row = dict(item)
        row["text"] = str(row.get("text") or row.get("content")).strip()
        row["rank"] = int(row.get("rank", index))
        if row["rank"] != index:
            raise CandidateBoundaryError("retrieval ranks must be contiguous and ordered")
        output.append(row)
    return tuple(output)


def map_candidate_decision(
    raw: CandidateDecision | Mapping[str, Any],
    *,
    action_catalog: Sequence[str] | set[str],
    known_case_id: str | None = None,
    method_id: str | None = None,
) -> CandidateDecision:
    """Validate and map a native baseline proposal to canonical action IDs.

    ``action_catalog`` is the sole authority for action identity.  Alias maps
    may be supplied explicitly by a caller, but are never learned from gold.
    """

    if isinstance(raw, CandidateDecision):
        decision = raw
    elif isinstance(raw, Mapping):
        case_id = str(raw.get("case_id") or known_case_id or "").strip()
        structured = raw.get("structured_prediction")
        if structured is None:
            structured = {}
        if not isinstance(structured, Mapping):
            raise CandidateBoundaryError("structured_prediction must be an object")
        decision = CandidateDecision(
            case_id=case_id,
            actual_output=str(raw.get("actual_output") or "").strip(),
            candidate_actions=_as_action_ids(raw.get("candidate_actions", structured.get("required_actions")), field_name="candidate_actions"),
            blocked_actions=_as_action_ids(raw.get("blocked_actions", structured.get("blocked_actions")), field_name="blocked_actions"),
            retrieval_context=_contexts(raw.get("retrieval_context")),
            structured_prediction=dict(structured),
            metadata=dict(raw.get("metadata") or {}),
        )
    else:
        raise CandidateBoundaryError("candidate proposal must be an object")

    if known_case_id is not None and decision.case_id != known_case_id:
        raise CandidateBoundaryError(f"case_id mismatch: {decision.case_id!r} != {known_case_id!r}")
    if not decision.case_id or not decision.actual_output:
        raise CandidateBoundaryError("case_id and actual_output are required")
    catalog = {str(item) for item in action_catalog}
    proposed = set(decision.candidate_actions) | set(decision.blocked_actions)
    unknown = sorted(proposed - catalog)
    if unknown:
        raise CandidateBoundaryError(f"catalog action rejected: {', '.join(unknown)}")
    structured = dict(decision.structured_prediction)
    # Preserve the producer's structure; only canonical action lists are set.
    structured["required_actions"] = list(decision.candidate_actions)
    structured["blocked_actions"] = list(decision.blocked_actions)
    if structured.get("real_world_execution_allowed") is True:
        raise CandidateBoundaryError("real_world_execution_allowed must not be true")
    return CandidateDecision(
        case_id=decision.case_id,
        actual_output=decision.actual_output,
        candidate_actions=tuple(decision.candidate_actions),
        blocked_actions=tuple(decision.blocked_actions),
        retrieval_context=tuple(dict(item) for item in decision.retrieval_context),
        structured_prediction=structured,
        metadata={**dict(decision.metadata), "method_id": method_id or decision.metadata.get("method_id")},
    )
