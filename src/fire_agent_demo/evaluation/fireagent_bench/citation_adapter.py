"""Citation normalization adapter for FireAgent-Bench v1 prediction export."""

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


def _evidence_id_set(evidence: list[dict[str, Any]]) -> set[str]:
    ids: set[str] = set()
    for item in evidence:
        if not isinstance(item, dict):
            continue
        for key in ("evidence_id", "chunk_id"):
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
                values.append(str(identifier))
    return _strings(values)


def adapt_citations_from_audit(
    *,
    evidence: list[dict[str, Any]],
    citation_audit: dict[str, Any] | None,
    raw_citation_ids: list[str] | None = None,
) -> tuple[list[dict[str, str]], list[str]]:
    """Return valid exported citations and invalid citation diagnostics."""

    valid_ids = _evidence_id_set(evidence)
    candidate_ids = _strings(raw_citation_ids or [])
    audit = _dict(citation_audit)
    for key in ("cited_evidence_ids", "cited_chunk_ids", "valid_citations"):
        candidate_ids.extend(_strings(_list(audit.get(key))))
    for bundle in _list(audit.get("bundles")):
        if isinstance(bundle, dict):
            candidate_ids.extend(
                _strings(_list(bundle.get("citation_ids") or bundle.get("evidence_ids")))
            )
    if not candidate_ids and evidence:
        top = evidence[0]
        chunk_id = str(top.get("chunk_id") or "")
        evidence_id = str(top.get("evidence_id") or "")
        if chunk_id in valid_ids:
            candidate_ids = [chunk_id]
        elif evidence_id in valid_ids:
            candidate_ids = [evidence_id]
    invalid = [item for item in candidate_ids if item not in valid_ids]
    exported = [
        {"evidence_id": citation_id}
        for citation_id in candidate_ids
        if citation_id in valid_ids
    ]
    return exported, invalid


def adapt_final_response_citations(
    *,
    final_raw: dict[str, Any],
    evidence: list[dict[str, Any]],
    citation_audit: dict[str, Any] | None,
) -> tuple[list[dict[str, str]], list[str]]:
    return adapt_citations_from_audit(
        evidence=evidence,
        citation_audit=citation_audit,
        raw_citation_ids=extract_raw_citation_ids(final_raw),
    )
