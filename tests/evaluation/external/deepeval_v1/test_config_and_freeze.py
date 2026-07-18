from __future__ import annotations

import copy
from pathlib import Path

import pytest
from jsonschema.exceptions import ValidationError

from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.config import (
    ConfigError,
    build_effective_config,
    config_sha256,
    load_config,
    validate_config,
)
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.io import (
    read_json,
    write_json,
    write_jsonl,
)
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.result_freeze import freeze_run
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.runner import run_evaluation


REPO_ROOT = Path(__file__).resolve().parents[4]


def _run(tmp_path, canonical_case, external_prediction, *, formal: bool = False) -> Path:
    cases_path = tmp_path / "cases.jsonl"
    predictions_path = tmp_path / "predictions.jsonl"
    write_jsonl(cases_path, [canonical_case])
    write_jsonl(predictions_path, [external_prediction])
    config = load_config(REPO_ROOT / "tests/fixtures/deepeval_external/mock_config.yaml")
    config["outputs"]["root"] = str(tmp_path / "outputs")
    config["cache"]["enabled"] = False
    config = build_effective_config(config, formal=formal)
    run_dir, _ = run_evaluation(
        cases=[canonical_case],
        predictions=[external_prediction],
        config=config,
        cases_path=cases_path,
        predictions_path=predictions_path,
        repo_root=REPO_ROOT,
        profile="output",
        run_id="formal_run" if formal else "development_run",
    )
    return run_dir


def test_config_rejects_inline_secret_and_unsafe_execution(monkeypatch) -> None:
    config = load_config(REPO_ROOT / "tests/fixtures/deepeval_external/mock_config.yaml")
    with_secret = copy.deepcopy(config)
    with_secret["judge"]["api_key"] = "must-not-be-here"
    with pytest.raises(ConfigError, match="environment-variable"):
        validate_config(with_secret)
    monkeypatch.setenv("REAL_WORLD_EXECUTION_ALLOWED", "true")
    with pytest.raises(ConfigError, match="must remain false"):
        validate_config(config)


def test_effective_config_freezes_provider_model_and_repetitions() -> None:
    original = load_config(REPO_ROOT / "tests/fixtures/deepeval_external/mock_config.yaml")
    effective = build_effective_config(
        original,
        judge_adapter="openai_compatible",
        judge_provider_id="fixture-provider",
        judge_model="fixture-model",
        repetitions=3,
        formal=True,
    )
    assert original["judge"]["adapter"] == "mock"
    assert effective["judge"]["adapter"] == "openai_compatible"
    assert effective["judge"]["provider_id"] == "fixture-provider"
    assert effective["judge"]["model"] == "fixture-model"
    assert effective["execution"]["execution_class"] == "formal"
    assert effective["execution"]["selected_repetitions"] == 3
    assert effective["effective_config_sha256"] != original["original_config_sha256"]
    assert effective["deepeval_config_sha256"] == effective["effective_config_sha256"]


def test_adapter_provider_and_model_are_each_part_of_frozen_identity() -> None:
    original = load_config(REPO_ROOT / "tests/fixtures/deepeval_external/mock_config.yaml")
    base = build_effective_config(original)
    adapter_changed = build_effective_config(
        original,
        judge_adapter="openai_compatible",
        judge_provider_id="mock",
        judge_model="mock-judge-v1",
    )
    provider_changed = build_effective_config(
        original,
        judge_provider_id="other-provider",
    )
    model_changed = build_effective_config(
        original,
        judge_model="other-model",
    )

    assert config_sha256(adapter_changed) != config_sha256(base)
    assert config_sha256(provider_changed) != config_sha256(base)
    assert config_sha256(model_changed) != config_sha256(base)


def test_secrets_in_extra_body_do_not_change_frozen_identity() -> None:
    original = load_config(REPO_ROOT / "tests/fixtures/deepeval_external/mock_config.yaml")
    first = copy.deepcopy(original)
    second = copy.deepcopy(original)
    first["judge"]["extra_body"] = {
        "enable_thinking": True,
        "api_key": "first-secret",
        "endpoint": "https://judge.invalid/v1?token=first-secret",
    }
    second["judge"]["extra_body"] = {
        "enable_thinking": True,
        "api_key": "second-secret",
        "endpoint": "https://judge.invalid/v1?token=second-secret",
    }

    assert config_sha256(build_effective_config(first)) == config_sha256(
        build_effective_config(second)
    )


def test_formal_repetition_downgrade_is_rejected() -> None:
    config = load_config(REPO_ROOT / "tests/fixtures/deepeval_external/mock_config.yaml")
    with pytest.raises(ConfigError, match="formal execution requires repetitions=3"):
        build_effective_config(config, formal=True, repetitions=1)


def test_formal_mock_run_is_explicitly_invalid(
    tmp_path, canonical_case, external_prediction
) -> None:
    manifest = read_json(
        _run(tmp_path, canonical_case, external_prediction, formal=True) / "manifest.json"
    )
    assert manifest["execution_class"] == "formal"
    assert manifest["repetitions"] == 3
    assert manifest["judge_adapter"] == "mock"
    assert manifest["judge_provider_id"] == "mock"
    assert manifest["formal_run_valid"] is False
    assert manifest["deepeval_telemetry_opt_out"] is True
    assert manifest["deepeval_error_reporting_enabled"] is False


def test_development_freeze_requires_explicit_override(
    tmp_path, canonical_case, external_prediction
) -> None:
    run = _run(tmp_path, canonical_case, external_prediction)
    with pytest.raises(ValueError, match="development runs require"):
        freeze_run(run, tmp_path / "artifacts")
    receipt = freeze_run(
        run, tmp_path / "artifacts", allow_development_freeze=True
    )
    assert receipt["formal"] is False
    assert receipt["publication_eligible"] is False
    assert receipt["development_artifact"] is True
    assert all(Path(path).exists() for path in receipt["frozen_files"])


def test_freeze_rejects_schema_invalid_and_dirty_formal_run(
    tmp_path, canonical_case, external_prediction
) -> None:
    run = _run(tmp_path, canonical_case, external_prediction)
    manifest = read_json(run / "manifest.json")
    invalid = copy.deepcopy(manifest)
    invalid.pop("effective_config_sha256")
    write_json(run / "manifest.json", invalid)
    with pytest.raises(ValidationError):
        freeze_run(run, tmp_path / "artifacts", allow_development_freeze=True)
    manifest.update(
        {
            "execution_class": "formal",
            "repetitions": 3,
            "formal_run_valid": False,
            "worktree_clean": False,
        }
    )
    write_json(run / "manifest.json", manifest)
    with pytest.raises(ValueError, match="formal gates failed"):
        freeze_run(run, tmp_path / "artifacts")


def test_freeze_blocks_excessive_judge_errors(
    tmp_path, canonical_case, external_prediction
) -> None:
    run = _run(tmp_path, canonical_case, external_prediction)
    manifest = read_json(run / "manifest.json")
    manifest["judge_error_count"] = 1
    write_json(run / "manifest.json", manifest)
    with pytest.raises(ValueError, match="judge error rate"):
        freeze_run(
            run,
            tmp_path / "artifacts",
            max_judge_error_rate=0.01,
            allow_development_freeze=True,
        )
