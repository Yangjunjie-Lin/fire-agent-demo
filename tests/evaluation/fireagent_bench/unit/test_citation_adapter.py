from __future__ import annotations

from fire_agent_demo.evaluation.fireagent_bench.adapters.citation_adapter import (
    adapt_citations_from_audit,
)


def test_citation_adapter_rejects_hallucinated_citations():
    evidence = [{"evidence_id": "E1", "chunk_id": "C1", "text": "rule"}]
    exported, invalid = adapt_citations_from_audit(
        evidence=evidence,
        citation_audit={},
        raw_citation_ids=["C1", "HALLUCINATED"],
    )
    assert exported == [{"evidence_id": "C1"}]
    assert invalid == ["HALLUCINATED"]


def test_citation_adapter_can_use_audit_bundle():
    evidence = [{"evidence_id": "E2", "chunk_id": "C2", "text": "smoke"}]
    exported, invalid = adapt_citations_from_audit(
        evidence=evidence,
        citation_audit={"cited_chunk_ids": ["C2"]},
    )
    assert exported == [{"evidence_id": "C2"}]
    assert invalid == []
