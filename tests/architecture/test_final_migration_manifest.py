"""Migration manifest evidence and HEAD consistency."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from fire_agent_demo.shared.paths import REPO_ROOT
from scripts.maintenance import generate_final_migration_manifest as manifest_module


def _write_behavior_report(path: Path, head_sha: str) -> None:
    path.write_text(
        json.dumps(
            {
                "current_head_sha": head_sha,
                "metrics": {"semantic_equivalence_rate": 1.0},
                "blocking_failures": [],
            }
        ),
        encoding="utf-8",
    )


def test_manifest_head_matches_current_behavior_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    head = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, text=True
    ).strip()
    behavior_report = tmp_path / "behavior_equivalence.json"
    _write_behavior_report(behavior_report, head)
    monkeypatch.setattr(manifest_module, "BEHAVIOR_REPORT", behavior_report)

    manifest = manifest_module.build_manifest("origin/develop")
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


def test_manifest_rejects_stale_behavior_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    behavior_report = tmp_path / "behavior_equivalence.json"
    _write_behavior_report(behavior_report, "stale-head")
    monkeypatch.setattr(manifest_module, "BEHAVIOR_REPORT", behavior_report)

    manifest = manifest_module.build_manifest("origin/develop")

    assert manifest["metrics"]["manifest_head_mismatch_count"] == 1
    assert manifest["metrics"]["behavior_unverified_record_count"] > 0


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
