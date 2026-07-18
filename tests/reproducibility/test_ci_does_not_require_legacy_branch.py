from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_ci_validates_checked_in_lineage_without_fetching_legacy_branch():
    workflow = (ROOT / ".github/workflows/python-tests.yml").read_text(encoding="utf-8")
    assert "Validate versioned integration lineage" in workflow
    assert "validate_integration_lineage.py" in workflow
    assert "refs/heads/codex/escp-completion" not in workflow
    assert "rev-parse origin/codex/escp-completion" not in workflow


def test_manifest_runtime_does_not_resolve_legacy_remote_branch():
    source = (
        ROOT
        / "src/fire_agent_demo/control_planes/evaluation/escp/manifest.py"
    ).read_text(encoding="utf-8")
    assert "origin/codex/escp-completion" not in source
