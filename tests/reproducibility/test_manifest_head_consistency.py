"""Manifest HEAD consistency reproducibility gate."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from fire_agent_demo.shared.paths import REPO_ROOT
from scripts.maintenance import generate_final_migration_manifest as manifest_module


def test_manifest_head_consistency(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    head = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, text=True
    ).strip()
    behavior_report = tmp_path / "behavior_equivalence.json"
    behavior_report.write_text(
        json.dumps(
            {
                "current_head_sha": head,
                "metrics": {"semantic_equivalence_rate": 1.0},
                "blocking_failures": [],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(manifest_module, "BEHAVIOR_REPORT", behavior_report)

    manifest = manifest_module.build_manifest("origin/develop")
    assert manifest["head_sha"] == head
    assert manifest["metrics"]["manifest_head_mismatch_count"] == 0
