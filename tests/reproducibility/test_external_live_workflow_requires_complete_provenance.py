from pathlib import Path


def test_external_live_workflow_requires_complete_provenance():
    text = Path(".github/workflows/external-deepeval-evaluation.yml").read_text(encoding="utf-8")
    assert "scripts/evaluation/contracts/validate_frozen_prediction_bundle.py" in text
    assert "--usage external-live" in text
