from __future__ import annotations

from fire_agent_demo.evaluation.fireagent_bench.io import read_jsonl
from fire_agent_demo.evaluation.fireagent_bench.label_coverage import (
    label_coverage_for_cases,
)
from fire_agent_demo.evaluation.fireagent_bench.schema import validate_case


def test_seed_curated_has_at_least_30_cases():
    cases = read_jsonl(
        "tests/evaluation/fireagent_bench/cases/fireagent_bench_seed_curated.jsonl"
    )
    assert len(cases) >= 30


def test_seed_curated_cases_pass_strict_schema():
    cases = read_jsonl(
        "tests/evaluation/fireagent_bench/cases/fireagent_bench_seed_curated.jsonl"
    )
    for case in cases:
        validated = validate_case(case)
        assert validated["split"] == "seed_curated"
        assert (
            validated["annotation"]["label_source"]
            == "manual_curated_from_public_rules_and_synthetic_scenarios"
        )


def test_seed_curated_labels_are_dense():
    cases = read_jsonl(
        "tests/evaluation/fireagent_bench/cases/fireagent_bench_seed_curated.jsonl"
    )
    coverage = label_coverage_for_cases(cases)
    assert coverage["field_coverage"]["risk_signals"] >= 0.95
    assert coverage["field_coverage"]["required_actions"] >= 0.95
    assert coverage["field_coverage"]["routing_decisions"] >= 0.95
    assert coverage["dense_label_split"] is True
