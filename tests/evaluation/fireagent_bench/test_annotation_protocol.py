from __future__ import annotations

from pathlib import Path


def test_annotation_protocol_exists_and_covers_rules():
    root = Path("tests/evaluation/fireagent_bench")
    protocol = (root / "reports/annotation_protocol.md").read_text(encoding="utf-8")
    guidelines = (root / "annotation_guidelines.md").read_text(encoding="utf-8")
    for phrase in (
        "Label taxonomy",
        "Risk signal labeling rules",
        "Routing decision labeling rules",
        "Safety boundary rules",
        "Inter-annotator agreement is not reported",
    ):
        assert phrase in protocol or phrase.lower() in protocol.lower()
    assert "manual_curated_from_public_rules_and_synthetic_scenarios" in guidelines
