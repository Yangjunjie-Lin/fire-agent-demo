from pathlib import Path


def test_internal_live_workflow_does_not_export_fixture_bundle():
    text = Path(".github/workflows/internal-live-model-evaluation.yml").read_text(encoding="utf-8")
    assert "--execution-class fixture" not in text
    assert "frozen_prediction_bundle_v1.json" not in text
