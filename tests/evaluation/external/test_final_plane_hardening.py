"""Final External plane isolation and offline-chain contracts."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

import pandas as pd
import pytest

from scripts.evaluation.external.deepeval.metrics.aggregate_judge_metrics import analyze_capability_results
from scripts.evaluation.external.deepeval.model_family_registry import (
    compare_model_families,
    load_model_family_registry,
    resolve_model_family,
)
from scripts.evaluation.external.deepeval.plotting.plot_external_results import plot_capability_results
from scripts.evaluation.external.deepeval.validate_external_outputs import validate_external_outputs
from scripts.evaluation.external.deepeval.dev.run_raw_fixture_evaluation import main as raw_fixture_main


def _write_indexed_run(root: Path, *, metrics: list[dict] | None = None) -> None:
    run = root / "runs" / "model__medium__r1"
    run.mkdir(parents=True)
    (run / "manifest.json").write_text(
        json.dumps({"run_id": "r1", "model": "model", "variant": "medium", "prediction_repetition": 1}),
        encoding="utf-8",
    )
    row = {
        "case_id": "case-1",
        "metrics": metrics if metrics is not None else [{
            "metric_id": "answer_relevancy",
            "applicable": True,
            "status": "completed",
            "score": 0.8,
            "passed": True,
            "threshold": 0.7,
            "reason": "fixture",
            "repetitions": [0.8],
            "repetition_statistics": {"median": 0.8, "standard_deviation": 0.0, "pass_agreement": 1.0},
        }],
    }
    (run / "per_case_results.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
    index = root / "manifests" / "deepeval_run_index.json"
    index.parent.mkdir(parents=True)
    index.write_text(json.dumps({"runs": [{
        "run_dir": run.as_posix(),
        "model": "model",
        "variant": "medium",
        "prediction_repetition": 1,
    }], "pipeline_execution_count": 0, "prediction_mutation_count": 0}), encoding="utf-8")


def test_external_aggregate_uses_run_index(tmp_path: Path) -> None:
    _write_indexed_run(tmp_path)
    result = analyze_capability_results(tmp_path)
    assert result["indexed_run_count"] == result["resolved_run_count"] == 1
    assert result["judge_metric_result_count"] == 1
    columns = set(pd.read_csv(tmp_path / "tables/external_model_variant_summary.csv").columns)
    assert "action_set_exact_match_accuracy" not in columns


def test_external_aggregate_rejects_missing_run_index(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="run index"):
        analyze_capability_results(tmp_path)


def test_external_aggregate_rejects_missing_run_dir(tmp_path: Path) -> None:
    index = tmp_path / "manifests/deepeval_run_index.json"
    index.parent.mkdir(parents=True)
    index.write_text(json.dumps({"runs": [{
        "run_dir": "runs/missing", "model": "m", "variant": "low",
        "prediction_repetition": 1,
    }]}), encoding="utf-8")
    with pytest.raises(FileNotFoundError, match="run directory"):
        analyze_capability_results(tmp_path)


def test_external_aggregate_rejects_empty_judge_metrics(tmp_path: Path) -> None:
    _write_indexed_run(tmp_path, metrics=[])
    with pytest.raises(ValueError, match="metric result count is zero"):
        analyze_capability_results(tmp_path)


def test_model_family_registry_resolution() -> None:
    registry = load_model_family_registry()
    assert resolve_model_family("gpt-5.6-sol", registry)["resolved_family"] == "gpt"
    assert resolve_model_family("gpt-5.6", registry)["resolved_family"] == "gpt"
    assert resolve_model_family("gpt-5.5", registry)["resolved_family"] == "gpt"
    unknown = compare_model_families("unknown-private-alias", "gpt-5.6", registry)
    assert unknown["same_model_family"] is None
    assert unknown["same_model_family_bias_risk"] is None


def test_ambiguous_model_family_is_null() -> None:
    registry = {
        "schema_version": "model-family-registry-v1",
        "families": {
            "one": {"model_family": "one", "model_id_patterns": ["^ambiguous-alias$"]},
            "two": {"model_family": "two", "model_id_patterns": ["^ambiguous-alias$"]},
        },
    }
    result = resolve_model_family("ambiguous-alias", registry)
    assert result["resolution_status"] == "ambiguous"
    assert result["resolved_family"] is None


def test_bundle_only_canonical_cli() -> None:
    result = subprocess.run(
        [sys.executable, "scripts/evaluation/external/deepeval/run_deepeval.py",
         "--cases", "cases.jsonl", "--predictions", "predictions.jsonl"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 2


def test_raw_fixture_cli_rejects_live_judge() -> None:
    with pytest.raises(SystemExit) as error:
        raw_fixture_main([
            "--cases", "cases.jsonl",
            "--predictions", "predictions.jsonl",
            "--config", "config.yaml",
            "--judge-adapter", "openai_compatible",
        ])
    assert error.value.code == 2


def test_mock_evaluate_aggregate_plot_end_to_end(tmp_path: Path) -> None:
    bundle = Path("tests/fixtures/evaluation/frozen_prediction_bundle_v1.json")
    before = bundle.read_bytes()
    root = tmp_path / "external"
    result = subprocess.run([
        sys.executable, "scripts/evaluation/external/deepeval/run_deepeval.py",
        "--bundle", str(bundle), "--judge-adapter", "mock",
        "--judge-provider-id", "mock", "--judge-model", "mock-judge-v1",
        "--config", "configs/evaluation/external_deepeval_v1.yaml",
        "--profile", "common", "--output-root", str(root),
    ], check=False)
    assert result.returncode == 0
    analyze_capability_results(root)
    manifest = plot_capability_results(root / "tables")
    report = validate_external_outputs(root)
    assert report["valid"] is True
    assert manifest["figure_paths"]
    assert bundle.read_bytes() == before
