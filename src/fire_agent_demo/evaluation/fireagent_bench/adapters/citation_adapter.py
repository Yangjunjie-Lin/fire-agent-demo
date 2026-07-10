"""Citation normalization adapter for FireAgent-Bench v1 prediction export.

Validates native composer/final_response citation IDs only. Does not invent
citations from evidence and does not promote citation_audit IDs into the
exported native citation list.
"""

from __future__ import annotations

from typing import Any


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _strings(values: list[Any]) -> list[str]:
    out: list[str] = []
    for value in values:
        text = str(value or "").strip()
        if text and text not in out:
            out.append(text)
    return out


def _evidence_id_set(
    evidence: list[dict[str, Any]],
    *,
    rules: list[dict[str, Any]] | None = None,
) -> set[str]:
    ids: set[str] = set()
    for item in evidence:
        if not isinstance(item, dict):
            continue
        for key in ("evidence_id", "chunk_id", "rule_id"):
            value = item.get(key)
            if value:
                ids.add(str(value))
    for item in rules or []:
        if not isinstance(item, dict):
            continue
        for key in ("rule_id", "evidence_id", "id"):
            value = item.get(key)
            if value:
                ids.add(str(value))
    return ids


def extract_raw_citation_ids(raw: dict[str, Any]) -> list[str]:
    citations = _list(raw.get("citations"))
    nested = _dict(raw.get("final_response"))
    citations.extend(_list(nested.get("citations")))
    values: list[str] = []
    for item in citations:
        if isinstance(item, str):
            values.append(item)
        elif isinstance(item, dict):
            identifier = (
                item.get("evidence_id")
                or item.get("chunk_id")
                or item.get("citation_id")
                or item.get("id")
            )
            if identifier:
                # Strip CIT_ prefix used by composer citation_id wrappers.
                text = str(identifier)
                if text.startswith("CIT_") and (
                    item.get("evidence_id") or item.get("chunk_id")
                ):
                    text = str(item.get("evidence_id") or item.get("chunk_id"))
                values.append(text)
    return _strings(values)


def extract_audit_citation_ids(citation_audit: dict[str, Any] | None) -> list[str]:
    """Collect audit-only citation IDs for diagnostics (never exported as native)."""

    audit = _dict(citation_audit)
    candidate_ids: list[str] = []
    for key in ("cited_evidence_ids", "cited_chunk_ids", "valid_citations"):
        candidate_ids.extend(_strings(_list(audit.get(key))))
    for bundle in _list(audit.get("bundles")):
        if isinstance(bundle, dict):
            candidate_ids.extend(
                _strings(_list(bundle.get("citation_ids") or bundle.get("evidence_ids")))
            )
    return _strings(candidate_ids)


def extract_raw_citation_records(raw: dict[str, Any]) -> list[dict[str, Any]]:
    """Preserve native citation objects (mapping fields) when present."""

    citations = list(_list(raw.get("citations")))
    nested = _dict(raw.get("final_response"))
    citations.extend(_list(nested.get("citations")))
    records: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in citations:
        if isinstance(item, str):
            text = item.strip()
            if text and text not in seen:
                seen.add(text)
                records.append({"evidence_id": text})
            continue
        if not isinstance(item, dict):
            continue
        evidence_id = str(
            item.get("evidence_id")
            or item.get("chunk_id")
            or item.get("id")
            or ""
        ).strip()
        if not evidence_id:
            citation_id = str(item.get("citation_id") or "").strip()
            if citation_id.startswith("CIT_"):
                evidence_id = citation_id[4:]
        if not evidence_id or evidence_id in seen:
            continue
        seen.add(evidence_id)
        record = {"evidence_id": evidence_id}
        for key in (
            "citation_id",
            "supports_action_ids",
            "supports_section",
            "source_id",
        ):
            if key in item and item[key] is not None:
                record[key] = item[key]
        records.append(record)
    return records


def validate_native_citations(
    *,
    evidence: list[dict[str, Any]],
    raw_citation_ids: list[str] | None = None,
    citation_audit: dict[str, Any] | None = None,
    rules: list[dict[str, Any]] | None = None,
    raw_citation_records: list[dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Validate native citation IDs only; return exported citations and invalid IDs.

    Empty native candidates yield an empty export (no invention from evidence).
    citation_audit IDs are ignored for export; callers may record them via
    extract_audit_citation_ids for diagnostics.
    Valid IDs include retrieved evidence chunk IDs and rule IDs.
    """

    _ = citation_audit  # audit must not become native citations
    valid_ids = _evidence_id_set(evidence, rules=rules)
    records = raw_citation_records
    if records is None:
        candidate_ids = _strings(raw_citation_ids or [])
        records = [{"evidence_id": citation_id} for citation_id in candidate_ids]
    invalid = [
        str(item.get("evidence_id"))
        for item in records
        if str(item.get("evidence_id") or "") not in valid_ids
    ]
    exported = [
        item for item in records if str(item.get("evidence_id") or "") in valid_ids
    ]
    return exported, invalid


# Backward-compatible alias: audit is no longer used for native export.
adapt_citations_from_audit = validate_native_citations


def adapt_final_response_citations(
    *,
    final_raw: dict[str, Any],
    evidence: list[dict[str, Any]],
    citation_audit: dict[str, Any] | None = None,
    rules: list[dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Validate native final_response/composer citations only."""

    return validate_native_citations(
        evidence=evidence,
        rules=rules,
        raw_citation_records=extract_raw_citation_records(final_raw),
        citation_audit=citation_audit,
    )
