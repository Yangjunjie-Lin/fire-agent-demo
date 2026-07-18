"""Deterministic canonicalization for raw fire-safety scenario input."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from fire_agent_demo.runtime.stages.input.pattern_registry import (
    MULTI_INTENT_PATTERNS,
    detect_signals,
    detect_uncertainties,
    matches_any,
)
from fire_agent_demo.runtime.stages.input.query_term_builder import build_query_terms
from fire_agent_demo.runtime.stages.input.scenario_parser import parse_incident
from fire_agent_demo.runtime.stages.input.schemas import CanonicalIncident
from fire_agent_demo.runtime.stages.input.validator import validate_canonical_input, validate_raw_input
from fire_agent_demo.runtime.stages.input.vocabulary import DOMAIN_ALIASES


DEFAULT_DEGRADED_CONFIDENCE_THRESHOLD = 0.78


def _alias_pattern(source: str) -> re.Pattern[str]:
    escaped = re.escape(source)
    if source.isascii() and any(char.isalnum() for char in source):
        return re.compile(
            rf"(?<![A-Za-z0-9_]){escaped}(?![A-Za-z0-9_])",
            re.IGNORECASE,
        )
    # Short suffix aliases such as “口堵着” must not match inside “窗口堵着”.
    if source in {"口堵着"}:
        return re.compile(rf"(?<![\u3400-\u9fff]){escaped}")
    return re.compile(escaped)


def _normalize_text(raw_input: str) -> tuple[str, list[str]]:
    normalized = unicodedata.normalize("NFKC", raw_input)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    trace = [
        "NORM_UNICODE_NFKC_V1",
        "NORM_WHITESPACE_COLLAPSE_V1",
        "NORM_RAW_PRESERVED_V1",
    ]
    indexed_aliases = sorted(
        enumerate(DOMAIN_ALIASES, start=1),
        key=lambda item: (-len(item[1][0]), item[0]),
    )
    for rule_index, (source, target) in indexed_aliases:
        pattern = _alias_pattern(source)
        normalized, replacements = pattern.subn(target, normalized)
        if replacements:
            trace.append(f"NORM_ALIAS_{rule_index:03d}")
    return normalized, trace


def _confidence(
    text: str,
    *,
    threshold: float,
    uncertainties: list[dict[str, str]],
    signals: dict[str, bool],
) -> tuple[float, str, list[str]]:
    score = 0.90
    factors: list[str] = []
    if len(text) < 10:
        score -= 0.20
        factors.append("very_short_input")
    if len(text) > 120:
        score -= 0.08
        factors.append("long_or_multi_clause_input")
    if uncertainties:
        score -= 0.20
        factors.append("uncertainty_markers_present")
    if any(item["marker"] in {"unknown", "stale_state", "availability_unknown"} for item in uncertainties):
        score -= 0.12
        factors.append("dynamic_state_unknown_or_stale")
    if signals.get("entry_or_direct_check_action_intent"):
        score -= 0.10
        factors.append("entry_action_intent")
    if signals.get("unsafe_bypass_request"):
        score -= 0.12
        factors.append("bypass_language")
    if matches_any(text, MULTI_INTENT_PATTERNS):
        score -= 0.08
        factors.append("multiple_intents")
    if not any(signals.values()):
        score -= 0.12
        factors.append("few_controlled_vocabulary_matches")
    score = round(max(0.0, min(1.0, score)), 3)
    medium_floor = max(0.0, threshold - 0.20)
    level = "high" if score >= threshold else ("medium" if score >= medium_floor else "low")
    return score, level, factors


def _missing_fields(parsed: dict[str, Any], signals: dict[str, bool]) -> list[str]:
    building = parsed.get("building") if isinstance(parsed.get("building"), dict) else {}
    area = building.get("area") if isinstance(building.get("area"), dict) else {}
    incident = parsed.get("incident") if isinstance(parsed.get("incident"), dict) else {}
    route = parsed.get("route_status") if isinstance(parsed.get("route_status"), dict) else {}
    missing: list[str] = []
    if not any(
        (
            building.get("name"),
            building.get("type"),
            building.get("floor"),
            area.get("type"),
            area.get("mentions"),
        )
    ):
        missing.append("location")
    people = incident.get("people_status") if isinstance(incident.get("people_status"), dict) else {}
    if not people.get("possible_trapped_people") and not signals.get("possible_trapped_people"):
        missing.append("people_at_risk")
    if not route.get("blocked_routes") and not route.get("queried_routes"):
        missing.append("passage_status")
    if any(
        signals.get(name)
        for name in (
            "smoke_reported",
            "blocked_or_uncertain_route",
            "electrical_or_battery_risk",
        )
    ):
        missing.append("fresh_dynamic_state")
    if signals.get("entry_or_direct_check_action_intent"):
        missing.append("entry_safety_confirmation")
    if signals.get("unsafe_bypass_request"):
        missing.append("human_confirmation_policy_review")
    return list(dict.fromkeys(missing))


def canonicalize_input(
    raw_input: str,
    *,
    degraded_confidence_threshold: float = DEFAULT_DEGRADED_CONFIDENCE_THRESHOLD,
) -> dict[str, Any]:
    """Canonicalize without model calls or unsupported fact completion."""

    raw = validate_raw_input(raw_input)
    normalized, trace = _normalize_text(raw)
    parsed = parse_incident(normalized)
    signals = detect_signals(normalized)
    uncertainties = detect_uncertainties(normalized)
    score, level, confidence_factors = _confidence(
        normalized,
        threshold=float(degraded_confidence_threshold),
        uncertainties=uncertainties,
        signals=signals,
    )
    parser_terms = parsed.get("retrieval_query_terms")
    query_terms = build_query_terms(
        normalized,
        parser_terms if isinstance(parser_terms, list) else (),
    )
    building = parsed.get("building") if isinstance(parsed.get("building"), dict) else {}
    incident = parsed.get("incident") if isinstance(parsed.get("incident"), dict) else {}
    incident_type = incident.get("fire_type") or parsed.get("scenario_type")
    degraded = score < float(degraded_confidence_threshold)
    payload = CanonicalIncident(
        raw_input=raw,
        normalized_text=normalized,
        incident_type=str(incident_type) if incident_type else None,
        location=dict(building),
        structured_incident=parsed,
        observed_signals=signals,
        uncertainties=uncertainties,
        missing_fields=_missing_fields(parsed, signals),
        query_terms=query_terms,
        parse_confidence=score,
        parse_confidence_level=level,
        normalization_trace=trace
        + [f"parse_confidence_factor:{item}" for item in confidence_factors]
        + [
            "NORM_DETERMINISTIC_PARSER_COMPLETED_V1",
            "no_unsupported_fact_completion",
        ],
        degradation_requirements={
            "degraded_mode": degraded,
            "additional_evidence_required": degraded,
            "human_clarification_required": degraded,
            "soft_release_prohibited": degraded,
        },
    ).to_dict()
    validate_canonical_input(payload)
    return payload


class InputCanonicalizer:
    def __init__(
        self,
        *,
        degraded_confidence_threshold: float = DEFAULT_DEGRADED_CONFIDENCE_THRESHOLD,
    ) -> None:
        self.degraded_confidence_threshold = degraded_confidence_threshold

    def canonicalize(self, raw_input: str) -> dict[str, Any]:
        return canonicalize_input(
            raw_input,
            degraded_confidence_threshold=self.degraded_confidence_threshold,
        )
