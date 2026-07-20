from pathlib import Path


def test_external_live_workflow_rejects_fixture_bundle():
    text = Path(".github/workflows/external-deepeval-evaluation.yml").read_text(encoding="utf-8")
    assert "--usage external-live" in text
    assert "frozen_prediction_bundle_v1.json" not in text
