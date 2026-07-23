from __future__ import annotations

from pathlib import Path

import pytest

from fire_agent_demo.control_planes.evaluation.module_baseline_v1.orchestrator import (
    build_checksum_manifest,
    run_comparison,
    validate_checksum_manifest,
)


REPO_ROOT = Path(__file__).resolve().parents[3]


def test_checksum_manifest_detects_mutation(tmp_path) -> None:
    artifact = tmp_path / "artifact.json"
    artifact.write_text("before", encoding="utf-8")
    manifest = build_checksum_manifest(tmp_path)
    assert validate_checksum_manifest(tmp_path, manifest) == []
    artifact.write_text("after", encoding="utf-8")
    assert validate_checksum_manifest(tmp_path, manifest) == ["checksum_mismatch:artifact.json"]


def test_run_directory_is_never_overwritten(tmp_path) -> None:
    run_id = "existing"
    (tmp_path / run_id).mkdir()
    with pytest.raises(FileExistsError, match="refusing overwrite"):
        run_comparison(
            repo_root=REPO_ROOT,
            external_repo=tmp_path / "not-needed",
            config_path=REPO_ROOT / "configs/evaluation/module_baseline_comparison_v1.yaml",
            output_root=tmp_path,
            run_id=run_id,
            run_dap=False,
        )
