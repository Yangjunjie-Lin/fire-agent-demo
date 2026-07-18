"""transactional_publish_one() full report contract tests."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from fire_agent_demo.control_planes.evaluation.freeze.freeze_status_consistency_validator import (
    validate_freeze_status_consistency_paths,
)
from fire_agent_demo.control_planes.evaluation.freeze.publish_validator import (
    PublishMapping,
    transactional_publish_batch,
    transactional_publish_one,
)


def _write_dir(base: Path, name: str, content: str = "payload") -> Path:
    path = base / name
    path.mkdir(parents=True, exist_ok=True)
    (path / ".keep").write_text(content, encoding="utf-8")
    return path


def _batch_level_keys() -> set[str]:
    return {
        "transaction_id",
        "publish_status",
        "publish_completed",
        "formal_artifacts_modified",
        "rollback_attempted",
        "rollback_completed",
        "cleanup_warning",
        "lock_warning",
        "lock_acquired",
        "lock_released",
        "lock_release_error",
        "backup_cleanup_attempted",
        "backup_cleanup_completed",
        "backup_paths_removed",
        "items",
        "item",
    }


def test_transactional_publish_one_returns_transaction_id(tmp_path: Path):
    src = _write_dir(tmp_path / "staging", "bundle", "v1")
    dest = tmp_path / "formal" / "bundle"
    report = transactional_publish_one(src, dest, use_lock=False)
    assert isinstance(report["transaction_id"], str)
    assert report["transaction_id"]


def test_transactional_publish_one_returns_batch_publish_status(tmp_path: Path):
    src = _write_dir(tmp_path / "staging", "bundle", "v1")
    dest = tmp_path / "formal" / "bundle"
    report = transactional_publish_one(src, dest, use_lock=False)
    assert report["publish_status"] == "passed"
    assert report["publish_completed"] is True


def test_transactional_publish_one_returns_lock_fields(tmp_path: Path):
    src = _write_dir(tmp_path / "staging", "bundle", "v1")
    dest = tmp_path / "formal" / "bundle"
    report = transactional_publish_one(src, dest, use_lock=False)
    assert "lock_acquired" in report
    assert "lock_released" in report
    assert "lock_release_error" in report
    assert "lock_warning" in report


def test_transactional_publish_one_returns_cleanup_fields(tmp_path: Path):
    src = _write_dir(tmp_path / "staging", "bundle", "v1")
    dest = tmp_path / "formal" / "bundle"
    dest.mkdir(parents=True)
    (dest / "old.txt").write_text("old", encoding="utf-8")
    report = transactional_publish_one(src, dest, use_lock=False)
    assert "backup_cleanup_attempted" in report
    assert "backup_cleanup_completed" in report
    assert "backup_paths_removed" in report
    assert "cleanup_warning" in report


def test_transactional_publish_one_returns_rollback_fields(tmp_path: Path):
    src = _write_dir(tmp_path / "staging", "bundle", "v1")
    dest = tmp_path / "formal" / "bundle"
    report = transactional_publish_one(src, dest, use_lock=False)
    assert "rollback_attempted" in report
    assert "rollback_completed" in report


def test_transactional_publish_one_items_length_one(tmp_path: Path):
    src = _write_dir(tmp_path / "staging", "bundle", "v1")
    dest = tmp_path / "formal" / "bundle"
    report = transactional_publish_one(src, dest, use_lock=False)
    assert len(report["items"]) == 1


def test_transactional_publish_one_item_equals_items_zero(tmp_path: Path):
    src = _write_dir(tmp_path / "staging", "bundle", "v1")
    dest = tmp_path / "formal" / "bundle"
    report = transactional_publish_one(src, dest, use_lock=False)
    assert report["item"] == report["items"][0]


def test_transactional_publish_one_success_item_destination_validated(tmp_path: Path):
    src = _write_dir(tmp_path / "staging", "bundle", "v1")
    dest = tmp_path / "formal" / "bundle"
    report = transactional_publish_one(src, dest, use_lock=False)
    assert report["item"]["destination_validated"] is True


def test_transactional_publish_one_preparation_failure_full_report(tmp_path: Path):
    dest = tmp_path / "formal" / "missing"
    dest.mkdir(parents=True)
    report = transactional_publish_one(
        tmp_path / "staging" / "missing",
        dest,
        use_lock=False,
    )
    assert report["publish_status"] == "failed_preflight"
    assert _batch_level_keys().issubset(report.keys())
    assert len(report["items"]) == 1
    assert report["item"] == report["items"][0]


def test_transactional_publish_one_rolled_back_full_report(tmp_path: Path):
    src = _write_dir(tmp_path / "staging", "bundle", "v1")
    dest = tmp_path / "formal" / "bundle"
    dest.mkdir(parents=True)
    (dest / "old.txt").write_text("old", encoding="utf-8")

    def validate_dest(path: Path) -> list[str]:
        return ["forced dest failure"]

    report = transactional_publish_one(src, dest, validate_dest=validate_dest, use_lock=False)
    assert report["publish_status"] == "rolled_back"
    assert report["transaction_id"]
    assert report["rollback_attempted"] is True
    assert report["item"]["rolled_back"] is True


def test_transactional_publish_one_rollback_failed_full_report(tmp_path: Path):
    src = _write_dir(tmp_path / "staging", "bundle", "v1")
    dest = tmp_path / "formal" / "bundle"
    dest.mkdir(parents=True)
    (dest / "old.txt").write_text("old", encoding="utf-8")

    def validate_dest(path: Path) -> list[str]:
        return ["forced dest failure"]

    with patch(
        "fire_agent_demo.control_planes.evaluation.freeze.publish_validator._cleanup_temps",
        side_effect=OSError("temp cleanup failed"),
    ):
        report = transactional_publish_one(src, dest, validate_dest=validate_dest, use_lock=False)
    assert report["publish_status"] == "rollback_failed"
    assert report["formal_artifacts_modified"] is True
    assert report["transaction_id"]


def test_transactional_publish_one_lock_warning_preserves_lock_release_error(
    tmp_path: Path, monkeypatch
):
    src = tmp_path / "staging" / "paper_artifact_manifest.json"
    src.parent.mkdir(parents=True)
    src.write_text('{"ok": true}', encoding="utf-8")
    dest = tmp_path / "formal" / "paper_artifact_manifest.json"
    dest.parent.mkdir(parents=True)

    def _boom(*args, **kwargs):
        raise RuntimeError("lock release exploded")

    monkeypatch.setattr(
        "fire_agent_demo.control_planes.evaluation.freeze.publish_validator.release_publish_lock",
        _boom,
    )
    report = transactional_publish_one(src, dest, use_lock=True, repo_root=tmp_path)
    assert report["lock_warning"] is True
    assert report["lock_release_error"]
    assert report["transaction_id"]


def test_transactional_publish_one_cleanup_warning_preserves_backup_fields(tmp_path: Path):
    src = _write_dir(tmp_path / "staging", "bundle", "v1")
    dest = tmp_path / "formal" / "bundle"
    dest.mkdir(parents=True)
    (dest / "old.txt").write_text("old", encoding="utf-8")
    with patch(
        "fire_agent_demo.control_planes.evaluation.freeze.publish_validator._remove_path",
        side_effect=OSError("forced cleanup failure"),
    ):
        report = transactional_publish_one(src, dest, use_lock=False)
    assert report["publish_status"] == "passed_with_cleanup_warning"
    assert report["cleanup_warning"] is True
    assert report["backup_cleanup_attempted"] is True
    assert report["backup_cleanup_completed"] is False


def test_transactional_publish_one_not_flattened_item_dict(tmp_path: Path):
    src = _write_dir(tmp_path / "staging", "bundle", "v1")
    dest = tmp_path / "formal" / "bundle"
    report = transactional_publish_one(src, dest, use_lock=False)
    assert "publish_status" in report
    assert "destination" not in report
    assert "dest" in report["item"]


def test_one_report_matches_batch_report_shape(tmp_path: Path):
    src = _write_dir(tmp_path / "staging", "bundle", "v1")
    dest = tmp_path / "formal" / "bundle"
    batch = transactional_publish_batch(
        [PublishMapping(source=src, destination=dest, required=True)],
        use_lock=False,
    )
    for key in (
        "transaction_id",
        "publish_status",
        "publish_completed",
        "formal_artifacts_modified",
        "rollback_attempted",
        "rollback_completed",
        "cleanup_warning",
        "lock_warning",
        "lock_acquired",
        "lock_released",
        "items",
    ):
        assert key in batch
    one = transactional_publish_one(
        _write_dir(tmp_path / "staging2", "bundle2", "v2"),
        tmp_path / "formal" / "bundle2",
        use_lock=False,
    )
    assert set(batch.keys()).issubset(set(one.keys()) | {"mapping_count", "required_mapping_count"})
    assert one["item"] == one["items"][0]


def test_final_disk_validator_rejects_not_started(tmp_path: Path):
    paper = tmp_path / "paper_artifact_manifest.json"
    publish = tmp_path / "publish_status.json"
    freeze = tmp_path / "freeze_run_status.json"
    paper.write_text(
        '{"transaction_id":"tx1","artifact_validation_status":"passed"}',
        encoding="utf-8",
    )
    publish.write_text(
        json.dumps(
            {
                "transaction_id": "tx1",
                "publish_status": "not_started",
                "publish_attempted": False,
                "publish_completed": False,
                "formal_artifacts_modified": False,
                "rollback_attempted": False,
                "rollback_completed": False,
                "post_publish_validation_passed": False,
                "cleanup_warning": False,
                "lock_warning": False,
                "lock_acquired": False,
                "lock_released": False,
            }
        ),
        encoding="utf-8",
    )
    freeze.write_text(
        json.dumps(
            {
                "transaction_id": "tx1",
                "freeze_status": "pending",
                "freeze_completion_status": "pending",
                "publish_status": "not_started",
                "exit_code": 0,
            }
        ),
        encoding="utf-8",
    )
    report = validate_freeze_status_consistency_paths(
        paper_manifest_path=paper,
        publish_status_path=publish,
        freeze_run_status_path=freeze,
    )
    assert report["freeze_status_consistency_passed"] is False
    assert any("not_started" in err for err in report["errors"])


def test_final_disk_validator_rejects_final_pending(tmp_path: Path):
    paper = tmp_path / "paper_artifact_manifest.json"
    publish = tmp_path / "publish_status.json"
    freeze = tmp_path / "freeze_run_status.json"
    paper.write_text(
        '{"transaction_id":"tx1","artifact_validation_status":"passed"}',
        encoding="utf-8",
    )
    publish.write_text(
        json.dumps(
            {
                "transaction_id": "tx1",
                "publish_status": "passed",
                "publish_attempted": True,
                "publish_completed": True,
                "formal_artifacts_modified": True,
                "rollback_attempted": False,
                "rollback_completed": False,
                "post_publish_validation_passed": True,
                "backup_cleanup_attempted": True,
                "backup_cleanup_completed": True,
                "backup_paths_removed": True,
                "cleanup_warning": False,
                "lock_warning": False,
                "lock_acquired": True,
                "lock_released": True,
            }
        ),
        encoding="utf-8",
    )
    freeze.write_text(
        json.dumps(
            {
                "transaction_id": "tx1",
                "freeze_status": "pending",
                "freeze_completion_status": "pending",
                "publish_status": "passed",
                "exit_code": 0,
            }
        ),
        encoding="utf-8",
    )
    report = validate_freeze_status_consistency_paths(
        paper_manifest_path=paper,
        publish_status_path=publish,
        freeze_run_status_path=freeze,
    )
    assert report["freeze_status_consistency_passed"] is False
    assert any("final freeze_status/completion=passed" in err for err in report["errors"])


def test_transactional_publish_one_custom_transaction_id(tmp_path: Path):
    src = _write_dir(tmp_path / "staging", "bundle", "v1")
    dest = tmp_path / "formal" / "bundle"
    report = transactional_publish_one(
        src,
        dest,
        use_lock=False,
        transaction_id="tx-custom-single",
    )
    assert report["transaction_id"] == "tx-custom-single"


def test_transactional_publish_one_custom_lock_path(tmp_path: Path):
    src = _write_dir(tmp_path / "staging", "bundle", "v1")
    dest = tmp_path / "formal" / "bundle"
    lock_path = tmp_path / "custom.lock"
    report = transactional_publish_one(
        src,
        dest,
        use_lock=True,
        repo_root=tmp_path,
        lock_path=lock_path,
        transaction_id="tx-lock",
    )
    assert report["lock_path"] == str(lock_path).replace("\\", "/")
    assert report["transaction_id"] == "tx-lock"
