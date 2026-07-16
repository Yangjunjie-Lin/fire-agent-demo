from __future__ import annotations

import copy
from pathlib import Path

from fire_agent_demo.evaluation.external.deepeval_v1.aggregation import (
    aggregate_results,
    bootstrap_ci,
)
from fire_agent_demo.evaluation.external.deepeval_v1.comparison import (
    build_comparison,
    compatibility_errors,
)
from fire_agent_demo.evaluation.external.deepeval_v1.io import read_json, read_jsonl


REPO_ROOT = Path(__file__).resolve().parents[4]
FIXTURES = REPO_ROOT / "tests/fixtures/deepeval_external/runs"


def test_bootstrap_is_deterministic_and_na_excluded() -> None:
    assert bootstrap_ci([0.5, 0.8, 0.9]) == bootstrap_ci([0.5, 0.8, 0.9])
    results = read_jsonl(FIXTURES / "baseline/per_case_results.jsonl")
    summary = aggregate_results(results)
    faithfulness = summary["metrics"]["faithfulness"]
    assert faithfulness["mean"] is None
    assert faithfulness["applicable_case_count"] == 0
    assert faithfulness["coverage"] == 0


def test_compatible_output_only_comparison_and_rag_exclusion(tmp_path) -> None:
    summary = build_comparison(
        [FIXTURES / "fireagent", FIXTURES / "baseline"], tmp_path / "comparison"
    )
    assert summary["comparison_valid"] is True
    assert summary["common_leaderboard"] == ["fireagent_fixture", "direct_llm_fixture"]
    assert summary["rag_leaderboard"] == ["fireagent_fixture"]
    leaderboard = (tmp_path / "comparison/leaderboard.md").read_text(encoding="utf-8")
    assert "N/A" in leaderboard


def test_different_judge_rubric_and_dataset_rejected() -> None:
    first = read_json(FIXTURES / "fireagent/manifest.json")
    second = copy.deepcopy(first)
    second["judge_model"] = "other"
    second["rubric_sha256"] = {"changed": "yes"}
    second["dataset_sha256"] = "other-data"
    errors = compatibility_errors([first, second])
    assert "run_2:judge_model_mismatch" in errors
    assert "run_2:rubric_sha256_mismatch" in errors
    assert "run_2:dataset_sha256_mismatch" in errors
