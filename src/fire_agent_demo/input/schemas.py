"""Typed contracts for deterministic input canonicalization."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True)
class CanonicalIncident:
    raw_input: str
    normalized_text: str
    incident_type: str | None
    location: dict[str, Any]
    structured_incident: dict[str, Any]
    observed_signals: dict[str, bool]
    uncertainties: list[dict[str, str]]
    missing_fields: list[str]
    query_terms: list[str]
    parse_confidence: float
    parse_confidence_level: str
    normalization_trace: list[str] = field(default_factory=list)
    degradation_requirements: dict[str, bool] = field(default_factory=dict)
    stage: str = "deterministic_input_canonicalization_v1"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

