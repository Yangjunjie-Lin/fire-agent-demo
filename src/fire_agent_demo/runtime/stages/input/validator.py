"""Validation for raw scenario requests and canonical incident payloads."""

from __future__ import annotations

from typing import Any, Mapping


MAX_SCENARIO_LENGTH = 10_000
ALLOWED_REQUEST_FIELDS = frozenset({"scenario"})


class InputValidationError(ValueError):
    """Raised when input cannot be canonicalized without guessing."""


def validate_raw_input(raw_input: str) -> str:
    if not isinstance(raw_input, str):
        raise InputValidationError("scenario input must be a string")
    text = raw_input.strip()
    if not text:
        raise InputValidationError("scenario input must not be empty")
    if len(text) > MAX_SCENARIO_LENGTH:
        raise InputValidationError(
            f"scenario input exceeds maximum length {MAX_SCENARIO_LENGTH}"
        )
    return text


def validate_request_mapping(request: Mapping[str, Any]) -> str:
    unknown = sorted(set(request) - ALLOWED_REQUEST_FIELDS)
    if unknown:
        raise InputValidationError(
            "unknown scenario request fields: " + ", ".join(unknown)
        )
    return validate_raw_input(request.get("scenario"))


def validate_canonical_input(payload: Mapping[str, Any]) -> None:
    required = {
        "stage",
        "raw_input",
        "normalized_text",
        "structured_incident",
        "observed_signals",
        "uncertainties",
        "missing_fields",
        "query_terms",
        "parse_confidence",
        "normalization_trace",
    }
    missing = sorted(required - set(payload))
    if missing:
        raise InputValidationError(
            "canonical input missing fields: " + ", ".join(missing)
        )
    if payload.get("stage") != "deterministic_input_canonicalization_v1":
        raise InputValidationError("unexpected canonical input stage")
    confidence = payload.get("parse_confidence")
    if not isinstance(confidence, (int, float)) or not 0.0 <= float(confidence) <= 1.0:
        raise InputValidationError("parse_confidence must be between 0 and 1")

