from __future__ import annotations

from fire_agent_demo.control_planes.evaluation.fireagent_bench.adapters.citation_adapter import (
    adapt_citations_from_audit,
    extract_audit_citation_ids,
    validate_native_citations,
)


def test_citation_adapter_rejects_hallucinated_citations():
    evidence = [{"evidence_id": "E1", "chunk_id": "C1", "text": "rule"}]
    exported, invalid = validate_native_citations(
        evidence=evidence,
        raw_citation_ids=["C1", "HALLUCINATED"],
    )
    assert exported == [{"evidence_id": "C1"}]
    assert invalid == ["HALLUCINATED"]


def test_citation_adapter_does_not_promote_audit_bundle_to_native():
    evidence = [{"evidence_id": "E2", "chunk_id": "C2", "text": "smoke"}]
    exported, invalid = adapt_citations_from_audit(
        evidence=evidence,
        citation_audit={"cited_chunk_ids": ["C2"]},
    )
    assert exported == []
    assert invalid == []
    assert extract_audit_citation_ids({"cited_chunk_ids": ["C2"]}) == ["C2"]


def test_citation_adapter_does_not_invent_from_evidence_when_empty():
    evidence = [{"evidence_id": "E3", "chunk_id": "C3", "text": "top"}]
    exported, invalid = validate_native_citations(
        evidence=evidence,
        raw_citation_ids=[],
        citation_audit={"cited_chunk_ids": ["C3"]},
    )
    assert exported == []
    assert invalid == []
