"""Architecture tests for evaluation-plane separation."""

from __future__ import annotations

from pathlib import Path

from scripts.maintenance.check_evaluation_architecture import build_report


def test_evaluation_system_separation() -> None:
    report = build_report()
    assert report["ok"] is True
    for key, value in report["metrics"].items():
        assert value == 0, f"{key}={value} findings={report['findings'].get(key.replace('_count',''), [])}"


def test_no_shared_plane_runner() -> None:
    report = build_report()
    assert report["metrics"]["shared_runner_count"] == 0
    assert report["metrics"]["legacy_live_models_runner_reference_count"] == 0


def test_no_shared_plane_metric_implementation() -> None:
    report = build_report()
    assert report["metrics"]["shared_metric_implementation_count"] == 0
    assert report["metrics"]["shared_plane_specific_metric_count"] == 0


def test_no_subprocess_cross_plane_delegation() -> None:
    report = build_report()
    assert report["metrics"]["internal_subprocess_calls_external_count"] == 0
    assert report["metrics"]["external_subprocess_calls_internal_count"] == 0
    assert report["metrics"]["internal_calls_shared_plane_runner_count"] == 0
    assert report["metrics"]["external_calls_shared_plane_runner_count"] == 0


def test_external_live_workflow_requires_bundle() -> None:
    text = Path(".github/workflows/external-deepeval-evaluation.yml").read_text(
        encoding="utf-8"
    )
    assert "predictions_path:" not in text
    assert "cases_path:" not in text


def test_internal_has_no_judge_metric_definitions() -> None:
    report = build_report()
    assert report["metrics"]["internal_judge_metric_definition_count"] == 0
    assert report["metrics"]["internal_deepeval_column_definition_count"] == 0


def test_internal_does_not_read_external_artifacts() -> None:
    assert build_report()["metrics"]["internal_judge_artifact_read_count"] == 0


def test_external_has_no_internal_metric_definitions() -> None:
    assert build_report()["metrics"]["external_internal_metric_definition_count"] == 0


def test_external_does_not_resolve_action_gold_or_recompute_safety() -> None:
    report = build_report()
    assert report["metrics"]["external_action_gold_resolution_count"] == 0
    assert report["metrics"]["external_safety_metric_recalculation_count"] == 0


def test_plotting_is_plane_specific() -> None:
    assert build_report()["metrics"]["cross_plane_plot_metric_definition_count"] == 0


def test_canonical_external_cli_is_bundle_only() -> None:
    assert build_report()["metrics"]["canonical_external_raw_input_path_count"] == 0


def test_no_sentinel_text_provenance_hashes() -> None:
    assert build_report()["metrics"]["sentinel_provenance_hash_count"] == 0


def test_model_family_does_not_use_string_split_heuristic() -> None:
    assert build_report()["metrics"]["model_family_string_heuristic_count"] == 0
