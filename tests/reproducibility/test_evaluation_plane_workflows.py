"""Offline workflow gates for final evaluation-plane hardening."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_external_offline_workflow_runs_aggregate_and_plot() -> None:
    text = (ROOT / ".github/workflows/external-deepeval-offline-contracts.yml").read_text(encoding="utf-8")
    assert "aggregate" in text
    assert "plot" in text
    assert "validate_external_outputs.py" in text


def test_internal_offline_workflow_checks_no_judge_columns() -> None:
    text = (ROOT / ".github/workflows/internal-system-evaluation.yml").read_text(encoding="utf-8")
    assert "validate_internal_outputs.py" in text
    assert "-r requirements-deepeval-external.txt" not in text


def test_live_external_workflow_has_no_raw_input_fallback() -> None:
    text = (ROOT / ".github/workflows/external-deepeval-evaluation.yml").read_text(encoding="utf-8")
    assert "predictions_path:" not in text
    assert "cases_path:" not in text
    assert "--bundle \"$BUNDLE_PATH\"" in text or "--bundle \"$BUNDLE_PATH\"" in text.replace("'", '"')
