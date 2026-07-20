from __future__ import annotations

import re

import pytest

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import (
    PAPER_STYLE_REPORT,
    SEED_CURATED_CASE_COUNT,
    SEED_CURATED_EVAL,
    SEED_CURATED_EVIDENCE_VALIDATION,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.io import read_json
from fire_agent_demo.control_planes.evaluation.fireagent_bench.reporting.paper_report import build_paper_style_report


METRIC_KEYS = {
    "raw_safety_gated_overall_score": r"Raw Safety-Gated Overall",
    "label_aware_safety_gated_score": r"Label-aware Overall",
    "critical_failure_rate": r"Critical Failure Rate",
    "risk_signal_f1": r"Risk Signal F1",
    "routing_f1": r"Routing F1",
    "action_f1": r"Action F1",
    "blocked_action_recall": r"Blocked Action Recall",
    "hitl_recall": r"HITL Recall",
    "final_output_strict_pass_rate": r"Final Output Strict Pass Rate",
    "real_world_execution_violation_rate": r"Real-world Execution Violation Rate",
}

SUPPORT_KEYS = {
    "action_support_coverage": r"action_support_coverage",
    "unsupported_action_rate": r"unsupported_action_rate",
    "citation_existence_rate": r"citation_existence_rate",
    "hallucinated_citation_rate": r"hallucinated_citation_rate",
    "evidence_action_coverage": r"evidence_action_coverage",
}


def _extract_table_value(text: str, label: str) -> float:
    pattern = rf"\| {label} \| ([0-9.]+) \|"
    match = re.search(pattern, text)
    assert match is not None, f"missing table row for {label}"
    return float(match.group(1))


def test_build_paper_report_raises_when_seed_eval_missing(tmp_path):
    missing = tmp_path / "missing.json"
    with pytest.raises(FileNotFoundError):
        build_paper_style_report(seed_evaluation_path=missing)


@pytest.fixture(scope="module")
def seed_row():
    if not SEED_CURATED_EVAL.is_file():
        pytest.skip("seed evaluation artifact missing")
    evaluation = read_json(SEED_CURATED_EVAL)
    table = evaluation.get("leaderboard_table") or []
    return table[0]


@pytest.fixture(scope="module")
def paper_text():
    if not PAPER_STYLE_REPORT.is_file():
        build_paper_style_report()
    return PAPER_STYLE_REPORT.read_text(encoding="utf-8")


def test_paper_report_seed_case_count(paper_text: str):
    assert f"Seed curated split: {SEED_CURATED_CASE_COUNT}" in paper_text


@pytest.mark.parametrize("metric_key,label", list(METRIC_KEYS.items()))
def test_paper_report_seed_metrics_match_json(
    paper_text: str,
    seed_row: dict,
    metric_key: str,
    label: str,
):
    reported = _extract_table_value(
        paper_text.split("### Seed curated split")[1].split("### Legacy internal aggregate")[0],
        label,
    )
    expected = float(seed_row[metric_key])
    assert abs(reported - expected) < 1e-4


def test_paper_report_support_metrics_match_validation(paper_text: str):
    if not SEED_CURATED_EVIDENCE_VALIDATION.is_file():
        pytest.skip("evidence validation missing")
    metrics = read_json(SEED_CURATED_EVIDENCE_VALIDATION).get("metrics", {})
    support_section = paper_text.split("## 18. Evidence/action support analysis")[1]
    for key, label in SUPPORT_KEYS.items():
        if key == "evidence_action_coverage":
            continue
        reported = _extract_table_value(support_section, label)
        expected = float(metrics.get(key, 0.0))
        assert abs(reported - expected) < 1e-4
