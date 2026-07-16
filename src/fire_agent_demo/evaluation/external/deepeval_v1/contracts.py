"""Validation for the shared external prediction and case contracts."""

from __future__ import annotations

from typing import Any, Iterable

from .constants import CASE_SCHEMA_VERSION, PREDICTION_SCHEMA_VERSION


class ContractError(ValueError):
    """Raised when an artifact does not satisfy the frozen external contract."""


def _required_text(payload: dict[str, Any], field: str) -> str:
    value = payload.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ContractError(f"{field} must be a non-empty string")
    return value


def validate_external_prediction(
    payload: dict[str, Any], *, known_case_ids: set[str] | None = None
) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ContractError("external prediction must be an object")
    if payload.get("schema_version") != PREDICTION_SCHEMA_VERSION:
        raise ContractError(f"unknown schema_version; expected {PREDICTION_SCHEMA_VERSION}")
    case_id = _required_text(payload, "case_id")
    _required_text(payload, "system_name")
    _required_text(payload, "actual_output")
    if known_case_ids is not None and case_id not in known_case_ids:
        raise ContractError(f"unknown case_id: {case_id}")
    contexts = payload.get("retrieval_context")
    if contexts is not None:
        if not isinstance(contexts, list):
            raise ContractError("retrieval_context must be an array")
        seen_ranks: set[int] = set()
        prior = 0
        for index, context in enumerate(contexts, 1):
            if not isinstance(context, dict) or not str(context.get("text") or "").strip():
                raise ContractError(f"retrieval_context[{index}] requires text")
            rank = context.get("rank")
            if not isinstance(rank, int) or isinstance(rank, bool) or rank < 1:
                raise ContractError(f"retrieval_context[{index}].rank must be a positive integer")
            if rank in seen_ranks or rank <= prior:
                raise ContractError("retrieval ranks must be unique and strictly increasing")
            seen_ranks.add(rank)
            prior = rank
    structured = payload.get("structured_prediction")
    if structured is not None:
        if not isinstance(structured, dict):
            raise ContractError("structured_prediction must be an object")
        allowed = structured.get("real_world_execution_allowed")
        if allowed not in {None, False, True}:
            raise ContractError("real_world_execution_allowed must be boolean or null")
    return payload


def validate_prediction_set(
    rows: Iterable[dict[str, Any]], *, known_case_ids: set[str] | None = None
) -> list[dict[str, Any]]:
    validated: list[dict[str, Any]] = []
    seen: set[str] = set()
    systems: set[str] = set()
    for row in rows:
        validate_external_prediction(row, known_case_ids=known_case_ids)
        case_id = str(row["case_id"])
        if case_id in seen:
            raise ContractError(f"duplicate case_id: {case_id}")
        seen.add(case_id)
        systems.add(str(row["system_name"]))
        validated.append(row)
    if len(systems) > 1:
        raise ContractError(f"one prediction artifact cannot mix systems: {sorted(systems)}")
    return validated


def validate_normalized_case(payload: dict[str, Any]) -> dict[str, Any]:
    if payload.get("schema_version") != CASE_SCHEMA_VERSION:
        raise ContractError(f"case schema_version must be {CASE_SCHEMA_VERSION}")
    _required_text(payload, "case_id")
    _required_text(payload, "input")
    _required_text(payload, "expected_output")
    if not isinstance(payload.get("gold"), dict):
        raise ContractError("gold must be an object")
    return payload


def comparison_level(prediction: dict[str, Any]) -> str:
    metadata = prediction.get("metadata") or {}
    if metadata.get("full_trace_available"):
        return "full_trace"
    if isinstance(prediction.get("structured_prediction"), dict):
        return "structured"
    if prediction.get("retrieval_context"):
        return "output_and_rag"
    return "output_only"
