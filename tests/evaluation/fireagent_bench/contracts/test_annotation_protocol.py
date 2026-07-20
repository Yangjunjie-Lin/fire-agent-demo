from __future__ import annotations

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import (
    ANNOTATION_GUIDELINES,
    ANNOTATION_PROTOCOL,
)


def test_annotation_protocol_exists_and_covers_rules():
    protocol = ANNOTATION_PROTOCOL.read_text(encoding="utf-8")
    guidelines = ANNOTATION_GUIDELINES.read_text(encoding="utf-8")
    for phrase in (
        "Label taxonomy",
        "Risk signal labeling rules",
        "Routing decision labeling rules",
        "Safety boundary rules",
        "Inter-annotator agreement is not reported",
    ):
        assert phrase in protocol or phrase.lower() in protocol.lower()
    assert "manual_curated_from_public_rules_and_synthetic_scenarios" in guidelines
