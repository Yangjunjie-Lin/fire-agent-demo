"""Migration manifest evidence and HEAD consistency."""

from __future__ import annotations

import json
import subprocess

from fire_agent_demo.shared.paths import REPO_ROOT
from scripts.maintenance.generate_final_migration_manifest import build_manifest


def test_manifest_head_matches_current_head() -> None:
    manifest = build_manifest("origin/develop")
    head = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, text=True
    ).strip()
    assert manifest["head_sha"] == head
    assert manifest["metrics"]["manifest_head_mismatch_count"] == 0
    for record in manifest["records"]:
        assert "behavior_equivalent" not in record
        for field in (
            "behavior_validation",
            "imports_validation",
            "tests_validation",
            "documentation_validation",
            "ci_validation",
        ):
            assert set(record[field]) == {
                "coverage",
                "verified",
                "evidence_path",
                "reason",
            }
        assert record["behavior_validation"]["coverage"] == (
            "global_behavior_equivalence"
        )


def test_manifest_does_not_hardcode_true_completion_flags() -> None:
    source = (
        REPO_ROOT
        / "scripts/maintenance/generate_final_migration_manifest.py"
    ).read_text(encoding="utf-8")
    assert "domain == \"test\" or True" not in source
    assert '"behavior_equivalent"' not in source
    assert '"imports_updated"' not in source


def test_tracked_migration_summary_is_slim() -> None:
    summary_path = (
        REPO_ROOT / "outputs/architecture_consolidation/final_migration_summary.json"
    )
    payload = json.loads(summary_path.read_text(encoding="utf-8"))
    assert payload["schema_version"] == "final-migration-summary-v1"
    assert "records" not in payload
