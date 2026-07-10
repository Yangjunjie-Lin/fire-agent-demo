from __future__ import annotations

from fire_agent_demo.evaluation.fireagent_bench.io import read_json
from fire_agent_demo.evaluation.fireagent_bench.label_coverage import (
    compare_label_coverage,
)
from fire_agent_demo.evaluation.fireagent_bench.support_grounding_audit import (
    support_grounding_audit,
)


def test_support_grounding_audit_reports_aggregate_metrics():
    payload = read_json(
        "tests/evaluation/fireagent_bench/results/seed_curated/full_system_mock_predictions.json"
    )
    audit = support_grounding_audit(payload["predictions"])
    metrics = audit["aggregate_metrics"]
    assert "action_support_coverage" in metrics
    assert "citation_existence_rate" in metrics
    assert "evidence_action_coverage" in metrics


def test_label_coverage_compare_separates_splits():
    from fire_agent_demo.evaluation.fireagent_bench.io import read_jsonl

    legacy = read_jsonl(
        "tests/evaluation/fireagent_bench/cases/fireagent_bench_test_public.jsonl"
    )
    seed = read_jsonl(
        "tests/evaluation/fireagent_bench/cases/fireagent_bench_seed_curated.jsonl"
    )
    comparison = compare_label_coverage(legacy, seed)
    assert comparison["legacy_public"]["case_count"] == 12
    assert comparison["seed_curated"]["case_count"] == 50
    assert (
        comparison["seed_curated"]["field_coverage"]["risk_signals"]
        > comparison["legacy_public"]["field_coverage"]["risk_signals"]
    )
