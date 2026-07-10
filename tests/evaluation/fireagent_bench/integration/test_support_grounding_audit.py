from __future__ import annotations

from fire_agent_demo.evaluation.fireagent_bench.core.artifact_paths import (
    SEED_CURATED_CASES,
    SEED_CURATED_PREDICTIONS,
    TEST_PUBLIC_CASES,
)
from fire_agent_demo.evaluation.fireagent_bench.core.io import read_json
from fire_agent_demo.evaluation.fireagent_bench.scoring.label_coverage import (
    compare_label_coverage,
)
from fire_agent_demo.evaluation.fireagent_bench.validation.support_grounding_audit import (
    support_grounding_audit,
)


def test_support_grounding_audit_reports_aggregate_metrics():
    payload = read_json(SEED_CURATED_PREDICTIONS)
    audit = support_grounding_audit(payload["predictions"])
    metrics = audit["aggregate_metrics"]
    assert "action_support_coverage" in metrics
    assert "citation_existence_rate" in metrics
    assert "evidence_action_coverage" in metrics


def test_label_coverage_compare_separates_splits():
    from fire_agent_demo.evaluation.fireagent_bench.core.io import read_jsonl

    legacy = read_jsonl(TEST_PUBLIC_CASES)
    seed = read_jsonl(SEED_CURATED_CASES)
    comparison = compare_label_coverage(legacy, seed)
    assert comparison["legacy_public"]["case_count"] == 12
    assert comparison["seed_curated"]["case_count"] == 50
    assert (
        comparison["seed_curated"]["field_coverage"]["risk_signals"]
        > comparison["legacy_public"]["field_coverage"]["risk_signals"]
    )
