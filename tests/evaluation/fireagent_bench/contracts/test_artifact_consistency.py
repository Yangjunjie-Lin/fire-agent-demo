from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import (
    ARCHIVE_SEED_40_DIR,
    PAPER_STYLE_REPORT,
    SEED_CURATED_CASE_COUNT,
    SEED_CURATED_CASES,
    SEED_CURATED_EVAL,
    SEED_CURATED_EVIDENCE_VALIDATION,
    SEED_CURATED_LEADERBOARD,
    SEED_CURATED_PREDICTIONS,
    SEED_CURATED_RESULTS_DIR,
    SEED_CURATED_TABLES_DIR,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.io import read_json, read_jsonl


def _case_count_from_eval(path: Path) -> int:
    payload = read_json(path)
    return int(payload.get("case_count") or 0)


@pytest.mark.parametrize(
    "artifact_path",
    [
        SEED_CURATED_EVAL,
        SEED_CURATED_LEADERBOARD,
        SEED_CURATED_EVIDENCE_VALIDATION,
    ],
)
def test_seed_curated_primary_artifacts_are_50_case(artifact_path: Path):
    if not artifact_path.is_file():
        pytest.skip(f"missing artifact: {artifact_path}")
    if artifact_path.name == "leaderboard_table.json":
        table = read_json(artifact_path)
        full_system = next(
            (row for row in table if row.get("method") == "full_system"),
            table[0] if table else {},
        )
        assert int(full_system.get("case_count") or 0) == SEED_CURATED_CASE_COUNT
        return
    if artifact_path.name == "evidence_asset_validation.json":
        payload = read_json(artifact_path)
        assert int(payload.get("prediction_count") or 0) == SEED_CURATED_CASE_COUNT
        return
    assert _case_count_from_eval(artifact_path) == SEED_CURATED_CASE_COUNT


def test_seed_curated_jsonl_case_count():
    cases = read_jsonl(SEED_CURATED_CASES)
    assert len(cases) == SEED_CURATED_CASE_COUNT


def test_seed_predictions_match_case_count():
    if not SEED_CURATED_PREDICTIONS.is_file():
        pytest.skip("seed predictions artifact missing")
    payload = read_json(SEED_CURATED_PREDICTIONS)
    predictions = payload.get("predictions", payload)
    assert len(predictions) == SEED_CURATED_CASE_COUNT


def test_label_coverage_summary_reports_50_cases():
    path = SEED_CURATED_TABLES_DIR / "label_coverage_summary.md"
    if not path.is_file():
        pytest.skip("label coverage summary missing")
    text = path.read_text(encoding="utf-8")
    match = re.search(r"seed_curated.*?case_count:\s*(\d+)", text, re.S)
    assert match is not None
    assert int(match.group(1)) == SEED_CURATED_CASE_COUNT


def test_readme_declares_50_seed_cases():
    readme = Path("benchmarks/fireagent_bench_v1/README.md").read_text(encoding="utf-8")
    assert "50" in readme and "seed_curated" in readme
    assert "40 manually curated" not in readme


def test_no_active_seed_result_json_with_40_cases():
    if not SEED_CURATED_RESULTS_DIR.is_dir():
        pytest.skip("seed_curated results dir missing")
    stale: list[str] = []
    for path in SEED_CURATED_RESULTS_DIR.glob("*_mock.json"):
        if _case_count_from_eval(path) != SEED_CURATED_CASE_COUNT:
            stale.append(str(path))
    assert not stale, f"stale 40-case artifacts remain active: {stale}"


def test_archive_not_used_by_paper_report_builder():
    report_text = Path(
        "scripts/evaluation/fireagent_bench/build_paper_report.py"
    ).read_text(encoding="utf-8")
    assert "archive" not in report_text.lower()
    if ARCHIVE_SEED_40_DIR.exists():
        assert str(ARCHIVE_SEED_40_DIR) not in report_text


def test_paper_report_exists_after_build():
    if not PAPER_STYLE_REPORT.is_file():
        pytest.skip("paper report not generated yet")
    text = PAPER_STYLE_REPORT.read_text(encoding="utf-8")
    assert f"{SEED_CURATED_CASE_COUNT} manually curated" in text
    seed_section = text.split("### Seed curated split")[1].split("### Legacy internal aggregate")[0]
    assert "Raw Safety-Gated Overall | 0.0000" not in seed_section
