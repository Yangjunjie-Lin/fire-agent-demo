"""Manifest HEAD consistency reproducibility gate."""

from __future__ import annotations

import subprocess

from fire_agent_demo.shared.paths import REPO_ROOT
from scripts.maintenance.generate_final_migration_manifest import build_manifest


def test_manifest_head_consistency() -> None:
    head = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, text=True
    ).strip()
    manifest = build_manifest("origin/develop")
    assert manifest["head_sha"] == head
    assert manifest["metrics"]["manifest_head_mismatch_count"] == 0
