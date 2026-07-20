"""Final Internal bundle provenance contracts."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.evaluation.internal.export_frozen_predictions import (
    build_bundle_from_predictions,
    evaluate_reproducibility_completeness,
)


PREDICTIONS = Path("tests/fixtures/live_model_evaluation/predictions/fixture_run/predictions.jsonl")
CASES = PREDICTIONS


def _assets(tmp_path: Path) -> dict[str, Path]:
    files = {}
    for name in ("capabilities", "runtime", "providers", "prompt"):
        path = tmp_path / f"{name}.asset"
        path.write_text(name, encoding="utf-8")
        files[name] = path
    return files


def test_fixture_export_records_placeholder_fields() -> None:
    bundle = build_bundle_from_predictions(
        predictions_path=PREDICTIONS,
        execution_class="fixture",
        resource_bundle_status="placeholder",
    )
    assert bundle.reproducibility_complete is False
    assert "runtime_config_sha256" in bundle.placeholder_fields
    assert bundle.provenance_validation is not None
    assert bundle.provenance_validation["complete"] is False


@pytest.mark.parametrize("field", ["runtime_config", "provider_catalog", "prompt_source", "capability_manifest"])
def test_development_export_requires_real_assets(tmp_path: Path, field: str) -> None:
    assets = _assets(tmp_path)
    kwargs = {
        "predictions_path": PREDICTIONS,
        "cases_path": CASES,
        "runtime_config": assets["runtime"],
        "provider_catalog": assets["providers"],
        "prompt_source": assets["prompt"],
        "capability_manifest": assets["capabilities"],
        "resource_bundle_status": "not_applicable",
        "execution_class": "development",
    }
    kwargs[field] = None
    with pytest.raises(ValueError, match="missing required development provenance asset"):
        build_bundle_from_predictions(**kwargs)


def test_development_export_requires_explicit_resource_policy(tmp_path: Path) -> None:
    assets = _assets(tmp_path)
    with pytest.raises(ValueError, match="resource_bundle_status"):
        build_bundle_from_predictions(
            predictions_path=PREDICTIONS,
            cases_path=CASES,
            runtime_config=assets["runtime"],
            provider_catalog=assets["providers"],
            prompt_source=assets["prompt"],
            capability_manifest=assets["capabilities"],
            execution_class="development",
        )


def test_formal_export_rejects_dirty_worktree(tmp_path: Path) -> None:
    assets = _assets(tmp_path)
    clean_manifest = tmp_path / "working_tree.json"
    clean_manifest.write_text('{"working_tree_clean": false}', encoding="utf-8")
    with pytest.raises(ValueError, match="working_tree_clean"):
        build_bundle_from_predictions(
            predictions_path=PREDICTIONS,
            cases_path=CASES,
            runtime_config=assets["runtime"],
            provider_catalog=assets["providers"],
            prompt_source=assets["prompt"],
            capability_manifest=assets["capabilities"],
            resource_bundle_status="not_applicable",
            working_tree_clean_manifest=clean_manifest,
            execution_class="formal",
        )


def test_reproducibility_requires_verified_assets() -> None:
    report = evaluate_reproducibility_completeness({
        "execution_class": "development",
        "producer_head_sha": "a" * 40,
        "producer_base_sha": "b" * 40,
        "dataset_sha256": "0" * 64,
        "cases_sha256": "c" * 64,
        "predictions_sha256": "d" * 64,
        "runtime_config_sha256": "e" * 64,
        "provider_catalog_sha256": "f" * 64,
        "capability_manifest_sha256": "1" * 64,
        "prompt_sha256": "2" * 64,
        "case_ids": ["c1"],
        "predictions": [{"case_id": "c1"}],
        "frozen_cases": [{"case_id": "c1"}],
        "repetitions": 1,
    })
    assert report["complete"] is False
    assert "dataset_sha256" in report["missing_fields"]
