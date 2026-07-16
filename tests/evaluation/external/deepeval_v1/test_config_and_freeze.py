from __future__ import annotations

import copy
from pathlib import Path

import pytest

from fire_agent_demo.evaluation.external.deepeval_v1.config import (
    ConfigError,
    load_config,
    validate_config,
)
from fire_agent_demo.evaluation.external.deepeval_v1.io import write_json
from fire_agent_demo.evaluation.external.deepeval_v1.result_freeze import freeze_run


REPO_ROOT = Path(__file__).resolve().parents[4]


def test_config_rejects_inline_secret_and_unsafe_execution(monkeypatch) -> None:
    config = load_config(REPO_ROOT / "tests/fixtures/deepeval_external/mock_config.yaml")
    config.pop("deepeval_config_sha256")
    config.pop("config_path")
    with_secret = copy.deepcopy(config)
    with_secret["judge"]["api_key"] = "must-not-be-here"
    with pytest.raises(ConfigError, match="environment-variable"):
        validate_config(with_secret)
    monkeypatch.setenv("REAL_WORLD_EXECUTION_ALLOWED", "true")
    with pytest.raises(ConfigError, match="must remain false"):
        validate_config(config)


def test_freeze_blocks_excessive_judge_errors_and_writes_compact_artifacts(tmp_path) -> None:
    run = tmp_path / "run"
    manifest = {
        "run_id": "fixture_run",
        "case_count": 1,
        "metric_set": ["answer_relevancy"],
        "repetitions": 1,
        "judge_error_count": 1,
    }
    write_json(run / "manifest.json", manifest)
    with pytest.raises(ValueError, match="freeze blocked"):
        freeze_run(run, tmp_path / "artifacts")
    manifest["judge_error_count"] = 0
    write_json(run / "manifest.json", manifest)
    (run / "report.md").write_text("# report\n", encoding="utf-8")
    write_json(run / "metric_summary.json", {"case_count": 1})
    receipt = freeze_run(run, tmp_path / "artifacts")
    assert receipt["judge_error_rate"] == 0
    assert all(Path(path).exists() for path in receipt["frozen_files"])
