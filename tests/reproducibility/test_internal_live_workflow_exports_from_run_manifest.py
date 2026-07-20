from pathlib import Path


def test_internal_live_workflow_exports_from_run_manifest():
    text = Path(".github/workflows/internal-live-model-evaluation.yml").read_text(encoding="utf-8")
    assert "--run-manifest" in text
    assert "run_provenance_manifest.json" in text
    assert "--execution-class development" in text
