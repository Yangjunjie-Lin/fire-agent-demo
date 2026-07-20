from pathlib import Path


def test_internal_live_workflow_validates_exported_bundle():
    text = Path(".github/workflows/internal-live-model-evaluation.yml").read_text(encoding="utf-8")
    assert "scripts/evaluation/contracts/validate_frozen_prediction_bundle.py" in text
    assert "--usage development" in text
