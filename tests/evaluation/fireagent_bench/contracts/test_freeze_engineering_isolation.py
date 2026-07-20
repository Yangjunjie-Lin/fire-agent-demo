"""Contract tests for engineering freeze isolation."""

from __future__ import annotations

import json
from pathlib import Path

from fire_agent_demo.control_planes.evaluation.freeze import orchestration as orch


def _patch_engineering_success(monkeypatch, tmp_path: Path, *, pipeline_code: int = 0) -> Path:
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    formal_manifest = (
        repo_root
        / "artifacts"
        / "fireagent_bench_v1"
        / "paper"
        / "manifests"
        / "paper_artifact_manifest.json"
    )
    monkeypatch.setattr(orch, "PAPER_ARTIFACT_MANIFEST", formal_manifest)
    monkeypatch.setattr(orch, "git_porcelain", lambda *, repo_root: [])
    monkeypatch.setattr(orch, "git_sha", lambda *, repo_root: "abc123")
    monkeypatch.setattr(orch, "behind_main_count", lambda *, repo_root: 1)
    monkeypatch.setattr(orch, "run_preflight", lambda config_path, *, repo_root: [])

    def fake_build_pipeline_steps(*, staging_root, **_kwargs):
        assert staging_root is not None
        return (
            [["freeze-step"]],
            staging_root / "artifacts" / "firebench_interop_v1" / "runner_seed_curated",
            staging_root / "artifacts" / "firebench_interop_v1" / "evaluator_seed_curated",
            staging_root
            / "outputs"
            / "interop"
            / "test_public"
            / "formal"
            / "awaiting_real_model_predictions.json",
        )

    monkeypatch.setattr(orch, "build_pipeline_steps", fake_build_pipeline_steps)
    monkeypatch.setattr(
        orch,
        "run_pipeline",
        lambda *_args, **_kwargs: (pipeline_code, None if pipeline_code == 0 else "forced"),
    )
    monkeypatch.setattr(
        orch,
        "run_validators",
        lambda **_kwargs: (
            {
                "head_consistency_passed": True,
                "interop_runner_leakage_scan_passed": True,
                "mock_formal_isolation_passed": True,
                "all_reports_synced": True,
                "all_checksums_valid": True,
                "deterministic_regeneration_passed": None,
                "resource_manifest_validation_passed": None,
                "runtime_config_validation_passed": None,
                "experiment_manifest_validation_passed": None,
                "performance_integrity_passed": None,
            },
            [],
        ),
    )
    monkeypatch.setattr(
        orch,
        "build_manifest",
        lambda *_args, **_kwargs: {
            "unexpected_changed_paths": [],
            "freeze_status": "pending",
        },
    )
    monkeypatch.setattr(
        orch,
        "atomic_publish",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("engineering freeze must not publish formal artifacts")
        ),
    )
    return repo_root


def test_engineering_freeze_does_not_touch_formal_paper_manifest(
    monkeypatch,
    tmp_path: Path,
):
    repo_root = _patch_engineering_success(monkeypatch, tmp_path)

    code = orch.run_freeze(
        orch.FreezeOptions(config=Path("missing.yaml"), skip_pytest=True),
        repo_root=repo_root,
    )

    assert code == 0
    formal_manifest = (
        repo_root
        / "artifacts"
        / "fireagent_bench_v1"
        / "paper"
        / "manifests"
        / "paper_artifact_manifest.json"
    )
    assert not formal_manifest.exists()
    statuses = list((repo_root / "outputs" / "freeze_engineering").glob("*/freeze_run_status.json"))
    assert len(statuses) == 1
    status = json.loads(statuses[0].read_text(encoding="utf-8"))
    assert status["execution_class"] == "engineering"
    assert status["formal_artifacts_modified"] is False
    assert status["atomic_publish_used"] is False
    assert status["exit_code"] == 0


def test_engineering_freeze_pipeline_failure_returns_nonzero(
    monkeypatch,
    tmp_path: Path,
):
    repo_root = _patch_engineering_success(monkeypatch, tmp_path, pipeline_code=7)

    code = orch.run_freeze(
        orch.FreezeOptions(config=Path("missing.yaml"), skip_pytest=True),
        repo_root=repo_root,
    )

    assert code == 3
    statuses = list((repo_root / "outputs" / "freeze_engineering").glob("*/freeze_run_status.json"))
    assert len(statuses) == 1
    status = json.loads(statuses[0].read_text(encoding="utf-8"))
    assert status["freeze_status"] == "failed"
    assert status["formal_artifacts_modified"] is False
    assert status["exit_code"] == 3
