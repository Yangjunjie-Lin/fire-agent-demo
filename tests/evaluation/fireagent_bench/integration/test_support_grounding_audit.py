from __future__ import annotations

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import (
    SEED_CURATED_CASES,
    TEST_PUBLIC_CASES,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.scoring.label_coverage import (
    compare_label_coverage,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.validation.support_grounding_audit import (
    support_grounding_audit,
)


def test_support_grounding_audit_reports_aggregate_metrics():
    """Exercise the audit with a hermetic prediction fixture.

    Generated seed predictions live under gitignored ``outputs/`` and are not
    guaranteed to exist in a clean CI checkout. The integration contract should
    validate the audit logic itself rather than depend on a prior local run.
    """

    predictions = [
        {
            "case_id": "fixture-1",
            "prediction": {
                "candidate_actions": [
                    {
                        "supporting_rule_ids": [],
                        "supporting_evidence_chunk_ids": ["chunk-1"],
                        "supporting_state_ids": [],
                    }
                ],
                "final_response": {
                    "citations": [{"evidence_id": "evidence-1"}],
                },
            },
            "trace": {
                "rule_evidence_layer": {"matches": []},
                "knowledge_evidence_layer": {
                    "results": [
                        {
                            "evidence_id": "evidence-1",
                            "chunk_id": "chunk-1",
                            "source_id": "source-1",
                            "source": {"content_hash": "hash-1"},
                        }
                    ]
                },
                "dynamic_state_layer": {"states": []},
            },
            "diagnostics": {},
        }
    ]

    audit = support_grounding_audit(predictions)
    metrics = audit["aggregate_metrics"]
    assert audit["prediction_count"] == 1
    assert metrics["action_support_coverage"] == 1.0
    assert metrics["citation_existence_rate"] == 1.0
    assert metrics["evidence_action_coverage"] == 1.0


def test_label_coverage_compare_separates_splits():
    from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.io import read_jsonl

    legacy = read_jsonl(TEST_PUBLIC_CASES)
    seed = read_jsonl(SEED_CURATED_CASES)
    comparison = compare_label_coverage(legacy, seed)
    assert comparison["legacy_public"]["case_count"] == 12
    assert comparison["seed_curated"]["case_count"] == 50
    assert (
        comparison["seed_curated"]["field_coverage"]["risk_signals"]
        > comparison["legacy_public"]["field_coverage"]["risk_signals"]
    )
