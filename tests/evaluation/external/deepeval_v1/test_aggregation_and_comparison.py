from __future__ import annotations

import copy
import os
import shutil
import subprocess
import sys
from pathlib import Path

from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.aggregation import (
    aggregate_results,
    bootstrap_ci,
)
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.comparison import (
    build_comparison,
    compatibility_errors,
)
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.io import read_json, read_jsonl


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
    assert summary["publication_eligible"] is False
    assert summary["execution_class"] == "development"
    assert summary["common_leaderboard"] == ["fireagent_fixture", "direct_llm_fixture"]
    assert summary["rag_leaderboard"] == ["fireagent_fixture"]
    leaderboard = (tmp_path / "comparison/leaderboard.md").read_text(encoding="utf-8")
    assert "N/A" in leaderboard
    assert "NOT ASSESSED" in leaderboard


def test_different_judge_rubric_and_dataset_rejected() -> None:
    first = read_json(FIXTURES / "fireagent/manifest.json")
    second = copy.deepcopy(first)
    second["judge_model"] = "other"
    second["rubric_sha256"] = {"changed": "eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee"}
    second["dataset_sha256"] = "eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee"
    errors = compatibility_errors([first, second])
    assert "run_2:judge_model_mismatch" in errors
    assert "run_2:rubric_sha256_mismatch" in errors
    assert "run_2:dataset_sha256_mismatch" in errors


def test_invalid_comparison_has_no_rankings_and_cli_returns_two(tmp_path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    shutil.copytree(FIXTURES / "fireagent", first)
    shutil.copytree(FIXTURES / "baseline", second)
    manifest = read_json(second / "manifest.json")
    manifest["judge_model"] = "different-judge"
    manifest["judge_config"]["model"] = "different-judge"
    from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.io import write_json

    write_json(second / "manifest.json", manifest)
    output = tmp_path / "invalid"
    summary = build_comparison([first, second], output)
    assert summary["comparison_valid"] is False
    assert summary["common_leaderboard"] == []
    assert summary["rag_leaderboard"] == []
    assert "judge_model_mismatch" in (output / "leaderboard.md").read_text(encoding="utf-8")
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join((str(REPO_ROOT / "src"), str(REPO_ROOT)))
    completed = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "scripts/evaluation/external/build_deepeval_comparison.py"),
            "--runs",
            str(first),
            str(second),
            "--output",
            str(tmp_path / "invalid_cli"),
        ],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 2


def test_development_and_formal_runs_cannot_mix() -> None:
    first = read_json(FIXTURES / "fireagent/manifest.json")
    second = copy.deepcopy(first)
    second["execution_class"] = "formal"
    second["formal_run_valid"] = False
    errors = compatibility_errors([first, second])
    assert "run_2:execution_class_mismatch" in errors
    assert "run_2:formal_run_invalid" in errors
