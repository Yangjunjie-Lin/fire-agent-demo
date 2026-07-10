from __future__ import annotations

import json
from pathlib import Path

import yaml

from fire_agent_demo.evaluation.resource_experiments import readiness


FIXTURES = Path(__file__).resolve().parent / "fixtures"
TINY_CASES = FIXTURES / "tiny_cases.jsonl"
REPO_ROOT = Path(__file__).resolve().parents[3]


def _write_config(tmp_path: Path, *, cases_path: Path, experiment_id: str) -> Path:
    payload = {
        "schema_version": "fireagent-resource-experiment-v1",
        "experiment_id": experiment_id,
        "experiment_type": "resource_benchmark",
        "formal_mode": False,
        "cases": {
            "path": str(cases_path.relative_to(REPO_ROOT)).replace("\\", "/")
            if cases_path.is_relative_to(REPO_ROOT)
            else str(cases_path),
            "split": "seed_curated",
            "evaluate": True,
        },
        "resource_config": "configs/resources/default_v1.yaml",
        "runtime_config": "configs/runtime/default_v1.yaml",
        "execution": {
            "method": "full_system",
            "input_llm_mode": "off",
            "agent_llm_mode": "off",
            "workers": 1,
            "shard_count": 1,
            "shard_index": 0,
            "resume": True,
            "checkpoint_every": 2,
            "warmup_cases": 1,
            "repetitions": 2,
            "preserve_input_order": True,
            "fail_fast": False,
            "max_failures": 20,
        },
        "output": {"root": str(tmp_path / "outputs").replace("\\", "/")},
    }
    config_path = tmp_path / f"{experiment_id}.yaml"
    config_path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    return config_path


def test_large_scale_readiness_reports_development_ready(
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.setattr(readiness, "git_clean_at_start", lambda _repo_root: True)
    monkeypatch.setattr(readiness, "behind_main_count", lambda *, repo_root: 0)
    monkeypatch.setattr(readiness, "_git_ahead_main_count", lambda _repo_root: 0)

    config_path = _write_config(
        tmp_path,
        cases_path=TINY_CASES,
        experiment_id="readiness_tiny",
    )
    report = readiness.check_large_scale_readiness(config_path, sample_cases=4)

    assert report["ready_for_development_large_scale"] is True
    assert report["ready_for_formal_large_scale"] is False
    assert report["checks"]["cases"]["case_count"] == 4
    assert report["checks"]["resources"]["ok"] is True
    assert report["checks"]["runtime_config"]["runtime_config_sha256"]
    assert report["checks"]["execution_plan"]["unique_after_shard"] == 4
    assert report["checks"]["execution_plan"]["warmup_count"] == 1
    assert report["checks"]["execution_plan"]["formal_execution_count_estimate"] == 8


def test_large_scale_readiness_blocks_duplicate_case_ids(
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.setattr(readiness, "git_clean_at_start", lambda _repo_root: True)
    monkeypatch.setattr(readiness, "behind_main_count", lambda *, repo_root: 0)
    monkeypatch.setattr(readiness, "_git_ahead_main_count", lambda _repo_root: 0)

    first_case = TINY_CASES.read_text(encoding="utf-8").splitlines()[0]
    duplicate_cases = tmp_path / "duplicate_cases.jsonl"
    duplicate_cases.write_text(first_case + "\n" + first_case + "\n", encoding="utf-8")
    config_path = _write_config(
        tmp_path,
        cases_path=duplicate_cases,
        experiment_id="readiness_duplicate",
    )
    report = readiness.check_large_scale_readiness(config_path, sample_cases=2)

    case = json.loads(first_case)
    assert report["ready_for_development_large_scale"] is False
    assert report["checks"]["cases"]["ok"] is False
    assert report["checks"]["cases"]["duplicate_case_ids"] == [case["case_id"]]
