"""Failure-state semantics and transaction audit closure tests."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from fire_agent_demo.control_planes.evaluation.freeze.freeze_status_consistency_validator import (
    validate_freeze_status_consistency,
)
from fire_agent_demo.control_planes.evaluation.freeze.orchestration import _finalize_serialized_freeze_publish
from fire_agent_demo.control_planes.evaluation.freeze.publish_validator import (
    PublishMapping,
    transactional_publish_batch,
)
from tests.evaluation.freeze.test_serialized_freeze_consistency import (
    _freeze_from_publish,
    _paper_manifest,
    _publish_status,
)


def test_failed_preflight_valid_combination_passes():
    publish = _publish_status(status="failed_preflight", tx="tx-new")
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(tx="tx-old"),
        publish_status=publish,
        freeze_run_status=_freeze_from_publish(publish, freeze="failed"),
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is True


def test_failed_preflight_publish_completed_true_fails():
    publish = _publish_status(status="failed_preflight", tx="tx-new", publish_completed=True)
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(tx="tx-old"),
        publish_status=publish,
        freeze_run_status=_freeze_from_publish(publish, freeze="failed"),
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is False


def test_lock_conflict_lock_acquired_true_fails():
    publish = _publish_status(status="lock_conflict", tx="tx-new", lock_acquired=True)
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(tx="tx-old"),
        publish_status=publish,
        freeze_run_status=_freeze_from_publish(publish, freeze="failed"),
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is False


def test_rolled_back_requires_rollback_attempted():
    publish = _publish_status(tx="tx-new", status="rolled_back", rollback_attempted=False)
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(tx="tx-old"),
        publish_status=publish,
        freeze_run_status=_freeze_from_publish(publish, freeze="failed"),
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is False


def test_rolled_back_lock_unreleased_without_warning_fails():
    publish = _publish_status(
        tx="tx-new",
        status="rolled_back",
        lock_released=False,
        lock_warning=False,
    )
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(tx="tx-old"),
        publish_status=publish,
        freeze_run_status=_freeze_from_publish(publish, freeze="failed"),
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is False


def test_final_not_started_rejected():
    publish = _publish_status()
    publish["publish_status"] = "not_started"
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(),
        publish_status=publish,
        freeze_run_status=_freeze_from_publish(publish, freeze="failed"),
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is False


def test_final_passed_pending_rejected_by_default():
    publish = _publish_status()
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(),
        publish_status=publish,
        freeze_run_status=_freeze_from_publish(publish, freeze="pending"),
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is False


def test_provisional_passed_pending_allowed():
    publish = _publish_status()
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(),
        publish_status=publish,
        freeze_run_status=_freeze_from_publish(publish, freeze="pending"),
        paper_manifest_present=True,
        allow_provisional_pass=True,
    )
    assert report["freeze_status_consistency_passed"] is True


def test_warning_pending_rejected_even_with_provisional_flag():
    publish = _publish_status(status="passed_with_cleanup_warning")
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(),
        publish_status=publish,
        freeze_run_status=_freeze_from_publish(publish, freeze="pending"),
        paper_manifest_present=True,
        allow_provisional_pass=True,
    )
    assert report["freeze_status_consistency_passed"] is False


def test_cleanup_warning_requires_lock_released_true():
    publish = _publish_status(
        status="passed_with_cleanup_warning",
        lock_released=False,
    )
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(),
        publish_status=publish,
        freeze_run_status=_freeze_from_publish(publish, freeze="failed_cleanup", exit_code=4),
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is False


def test_mirror_publish_attempted_mismatch_fails():
    publish = _publish_status()
    freeze = _freeze_from_publish(publish)
    freeze["publish_attempted"] = False
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(),
        publish_status=publish,
        freeze_run_status=freeze,
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is False


def test_mirror_lock_release_error_mismatch_fails():
    publish = _publish_status(status="passed_with_lock_warning")
    freeze = _freeze_from_publish(publish, freeze="failed_lock_cleanup", exit_code=4)
    freeze["lock_release_error"] = "different error"
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(),
        publish_status=publish,
        freeze_run_status=freeze,
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is False


def test_cleanup_temp_exception_returns_rollback_failed(tmp_path: Path):
    src = tmp_path / "staging" / "paper"
    src.mkdir(parents=True)
    dest = tmp_path / "formal" / "paper_artifact_manifest.json"
    dest.parent.mkdir(parents=True)
    dest.write_text(json.dumps(_paper_manifest(tx="tx-old")), encoding="utf-8")
    (src / "paper_artifact_manifest.json").write_text(
        json.dumps(_paper_manifest(tx="tx-new")), encoding="utf-8"
    )

    def validate_dest(path: Path) -> list[str]:
        if path == dest:
            return ["forced post-publish validation failure"]
        return []

    with patch(
        "fire_agent_demo.control_planes.evaluation.freeze.publish_validator._cleanup_temps",
        side_effect=OSError("temp cleanup failed"),
    ):
        report = transactional_publish_batch(
            [
                PublishMapping(
                    source=src / "paper_artifact_manifest.json",
                    destination=dest,
                    required=True,
                )
            ],
            validate_dest=validate_dest,
            use_lock=False,
            transaction_id="tx-new",
        )
    assert report["publish_status"] == "rollback_failed"
    assert report["formal_artifacts_modified"] is True


def test_lock_release_exception_does_not_escape(tmp_path: Path, monkeypatch):
    src = tmp_path / "staging" / "paper"
    src.mkdir(parents=True)
    dest = tmp_path / "formal" / "paper_artifact_manifest.json"
    dest.parent.mkdir(parents=True)
    (src / "paper_artifact_manifest.json").write_text(
        json.dumps(_paper_manifest(tx="tx-new")), encoding="utf-8"
    )

    def _boom(*args, **kwargs):
        raise RuntimeError("lock release exploded")

    monkeypatch.setattr(
        "fire_agent_demo.control_planes.evaluation.freeze.publish_validator.release_publish_lock",
        _boom,
    )
    report = transactional_publish_batch(
        [PublishMapping(source=src / "paper_artifact_manifest.json", destination=dest, required=True)],
        use_lock=True,
        transaction_id="tx-new",
        repo_root=tmp_path,
    )
    assert report["publish_status"] in {
        "passed_with_lock_warning",
        "passed",
        "passed_with_cleanup_warning",
        "passed_with_post_commit_warning",
    }
    assert report["lock_warning"] is True
    assert report["lock_release_error"]


def test_per_mapping_validation_independent(tmp_path: Path):
    good_src = tmp_path / "staging" / "good"
    bad_src = tmp_path / "staging" / "bad"
    good_src.mkdir(parents=True)
    bad_src.mkdir(parents=True)
    good_dest = tmp_path / "formal" / "good.json"
    bad_dest = tmp_path / "formal" / "bad.json"
    good_dest.parent.mkdir(parents=True)
    good_src.joinpath("good.json").write_text('{"ok": true}', encoding="utf-8")
    bad_src.joinpath("bad.json").write_text('{"ok": false}', encoding="utf-8")

    def validate_dest(path: Path) -> list[str]:
        if path == bad_dest:
            return ["bad destination"]
        return []

    report = transactional_publish_batch(
        [
            PublishMapping(source=bad_src / "bad.json", destination=bad_dest, required=True),
            PublishMapping(source=good_src / "good.json", destination=good_dest, required=True),
        ],
        validate_dest=validate_dest,
        use_lock=False,
        transaction_id="tx-mixed",
    )
    assert report["publish_status"] == "rolled_back"
    items = {item["dest"]: item for item in report["items"]}
    assert items[str(bad_dest).replace("\\", "/")]["destination_validated"] is False
    assert items[str(good_dest).replace("\\", "/")]["destination_validated"] is True
    assert report["validated_count"] == 1


def test_file_destination_rollback_cleans_real_residue_paths(tmp_path: Path):
    src = tmp_path / "staging" / "paper"
    src.mkdir(parents=True)
    dest = tmp_path / "formal" / "paper_artifact_manifest.json"
    dest.parent.mkdir(parents=True)
    dest.write_text(json.dumps(_paper_manifest(tx="tx-old")), encoding="utf-8")
    (src / "paper_artifact_manifest.json").write_text(
        json.dumps(_paper_manifest(tx="tx-new")), encoding="utf-8"
    )
    temp_path = dest.with_name(f".{dest.name}.publish_tmp_tx-new")
    backup_path = dest.with_name(f".{dest.name}.publish_bak_tx-new")
    failed_path = dest.with_name(f".{dest.name}.publish_failed_tx-new")

    def validate_dest(path: Path) -> list[str]:
        if path == dest:
            return ["forced post-publish validation failure"]
        return []

    report = transactional_publish_batch(
        [PublishMapping(source=src / "paper_artifact_manifest.json", destination=dest, required=True)],
        validate_dest=validate_dest,
        use_lock=False,
        transaction_id="tx-new",
    )
    assert report["publish_status"] == "rolled_back"
    assert not temp_path.exists()
    assert not backup_path.exists()
    assert not failed_path.exists()


def test_directory_destination_rollback_cleans_residue(tmp_path: Path):
    src = tmp_path / "staging" / "bundle"
    src.mkdir(parents=True)
    (src / "file.txt").write_text("v2", encoding="utf-8")
    dest = tmp_path / "formal" / "bundle"
    dest.mkdir(parents=True)
    (dest / "file.txt").write_text("v1", encoding="utf-8")
    temp_path = dest.with_name(f".{dest.name}.publish_tmp_tx-dir")
    backup_path = dest.with_name(f".{dest.name}.publish_bak_tx-dir")
    failed_path = dest.with_name(f".{dest.name}.publish_failed_tx-dir")

    def validate_dest(path: Path) -> list[str]:
        if path == dest:
            return ["forced post-publish validation failure"]
        return []

    report = transactional_publish_batch(
        [PublishMapping(source=src, destination=dest, required=True)],
        validate_dest=validate_dest,
        use_lock=False,
        transaction_id="tx-dir",
    )
    assert report["publish_status"] == "rolled_back"
    assert not temp_path.exists()
    assert not backup_path.exists()
    assert not failed_path.exists()
    assert (dest / "file.txt").read_text(encoding="utf-8") == "v1"


def test_finalize_provisional_then_final_pass(tmp_path: Path):
    paper = tmp_path / "paper_artifact_manifest.json"
    paper.write_text(json.dumps(_paper_manifest()), encoding="utf-8")
    run_root = tmp_path / "run"
    run_root.mkdir()
    publish_report = _publish_status()
    exit_code, consistency = _finalize_serialized_freeze_publish(
        run_root=run_root,
        paper_manifest_path=paper,
        publish_report=publish_report,
        execution_class="formal",
        source_commit_sha="abc1234",
        behind_main=0,
        source_tree_clean_at_start=True,
        staging_used=True,
        atomic_publish_used=True,
        freeze_status="pending",
        freeze_completion_status="pending",
        exit_code=0,
        require_final_pass=True,
        repo_root=tmp_path,
    )
    assert exit_code == 0
    assert consistency["freeze_status_consistency_passed"] is True
