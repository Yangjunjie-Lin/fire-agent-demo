"""External live workflow must require FrozenPredictionBundle inputs only."""

from __future__ import annotations

from pathlib import Path


def test_external_live_workflow_requires_bundle() -> None:
    text = Path(".github/workflows/external-deepeval-evaluation.yml").read_text(
        encoding="utf-8"
    )
    assert "predictions_path:" not in text
    assert "cases_path:" not in text
    assert "FrozenPredictionBundle required" in text
    assert "Provide either bundle_path OR source artifact inputs, not both." in text
    assert "--bundle \"$BUNDLE_PATH\"" in text or "--bundle \"$BUNDLE_PATH\"" in text.replace(
        "'", '"'
    )
