"""Deterministic query-term generation for downstream retrieval."""

from __future__ import annotations

from collections.abc import Iterable

from fire_agent_demo.runtime.stages.input.vocabulary import QUERY_TERM_GROUPS


def _unique(values: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(value for value in values if value))


def build_query_terms(normalized_text: str, parser_terms: Iterable[str] = ()) -> list[str]:
    lower = normalized_text.lower()
    generated: list[str] = list(parser_terms)
    for cues, terms in QUERY_TERM_GROUPS:
        if any(cue.lower() in lower for cue in cues):
            generated.extend(terms)
    return _unique(generated)

