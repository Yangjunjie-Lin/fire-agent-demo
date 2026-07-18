"""Publish state machine closure tests for formal freeze infrastructure."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from fire_agent_demo.control_planes.evaluation.freeze.freeze_status_consistency_validator import (
    COMMITTED_PUBLISH_STATUSES,
    KNOWN_FREEZE_COMPLETION_STATUSES,
    KNOWN_FREEZE_STATUSES,
    KNOWN_PUBLISH_STATUSES,
    validate_freeze_status_consistency,
    validate_freeze_status_consistency_paths,
)
from fire_agent_demo.control_planes.evaluation.freeze.publish_validator import (
    PublishMapping,
    build_publish_report,
    transactional_publish_batch,
)
from tests.evaluation.freeze.test_serialized_freeze_consistency import (
    _freeze_from_publish,
    _paper_manifest,
    _publish_status,
)

STANDARD_PUBLISH_REPORT_FIELDS = (
    "transaction_id",
    "publish_status",
    "mapping_count",
    "required_mapping_count",
    "prepared_count",
    "swapped_count",
    "validated_count",
    "publish_completed",
    "formal_artifacts_modified",
    "rollback_required",
    "rollback_attempted",
    "rollback_completed",
    "post_publish_validation_passed",
    "backup_paths_removed",
    "backup_cleanup_attempted",
    "backup_cleanup_completed",
    "cleanup_warning",
    "cleanup_errors",
    "lock_acquired",
    "lock_path",
    "lock_released",
    "lock_release_error",
    "lock_warning",
    "published_paths",
    "errors",
    "items",
)


@pytest.mark.parametrize("status", sorted(COMMITTED_PUBLISH_STATUSES))
def test_committed_statuses_require_full_transaction_semantics(status: str):
    publish = _publish_status(status=status)
    freeze_name = {
        "passed": "passed",
        "passed_with_cleanup_warning": "failed_cleanup",
        "passed_with_lock_warning": "failed_lock_cleanup",
        "passed_with_post_commit_warning": "failed_post_commit_cleanup",
    }[status]
    freeze = _freeze_from_publish(
        publish,
        freeze=freeze_name,
        exit_code=0 if status == "passed" else 4,
    )
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(),
        publish_status=publish,
        freeze_run_status=freeze,
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is True


def test_committed_cleanup_warning_requires_publish_completed():
    publish = _publish_status(status="passed_with_cleanup_warning", publish_completed=False)
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(),
        publish_status=publish,
        freeze_run_status=_freeze_from_publish(publish, freeze="failed_cleanup", exit_code=4),
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is False
    assert any("publish_completed=true" in err for err in report["errors"])


def test_committed_lock_warning_requires_formal_artifacts_modified():
    publish = _publish_status(
        status="passed_with_lock_warning",
        formal_artifacts_modified=False,
        lock_released=False,
    )
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(),
        publish_status=publish,
        freeze_run_status=_freeze_from_publish(
            publish, freeze="failed_lock_cleanup", lock_released=False, exit_code=4
        ),
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is False


def test_committed_post_commit_warning_requires_post_publish_validation():
    publish = _publish_status(
        status="passed_with_post_commit_warning",
        post_publish_validation_passed=False,
        lock_released=False,
    )
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(),
        publish_status=publish,
        freeze_run_status=_freeze_from_publish(
            publish,
            freeze="failed_post_commit_cleanup",
            lock_released=False,
            exit_code=4,
        ),
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is False


def test_committed_with_rollback_attempted_fails():
    publish = _publish_status(status="passed", rollback_attempted=True)
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(),
        publish_status=publish,
        freeze_run_status=_freeze_from_publish(publish),
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is False
    assert any("rollback_attempted=false" in err for err in report["errors"])


def test_committed_with_artifact_validation_failed_fails():
    publish = _publish_status(status="passed")
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(artifact_validation="failed"),
        publish_status=publish,
        freeze_run_status=_freeze_from_publish(publish),
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is False


@pytest.mark.parametrize(
    ("bad_status", "field"),
    [
        ("pased", "publish_status"),
        ("rollback_fail", "publish_status"),
        ("passed_warning", "publish_status"),
        ("", "publish_status"),
        ("completed_ok", "freeze_status"),
        ("success", "freeze_completion_status"),
    ],
)
def test_unknown_or_typo_status_rejected(bad_status: str, field: str):
    publish = _publish_status()
    freeze = _freeze_from_publish(publish)
    if field == "publish_status":
        publish["publish_status"] = bad_status
    elif field == "freeze_status":
        freeze["freeze_status"] = bad_status
    else:
        freeze["freeze_completion_status"] = bad_status
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(),
        publish_status=publish,
        freeze_run_status=freeze,
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is False
    assert any("unknown" in err or "empty" in err for err in report["errors"])


def test_two_same_unknown_freeze_statuses_still_fail():
    publish = _publish_status()
    freeze = _freeze_from_publish(publish)
    freeze["freeze_status"] = "typo_state"
    freeze["freeze_completion_status"] = "typo_state"
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(),
        publish_status=publish,
        freeze_run_status=freeze,
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is False


def test_all_known_status_enums_are_valid():
    for status in KNOWN_PUBLISH_STATUSES - {"not_started"}:
        publish = _publish_status(status=status) if status in COMMITTED_PUBLISH_STATUSES else _publish_status(
            tx="tx-new", status=status
        )
        freeze_status = {
            "passed": "passed",
            "passed_with_cleanup_warning": "failed_cleanup",
            "passed_with_lock_warning": "failed_lock_cleanup",
            "passed_with_post_commit_warning": "failed_post_commit_cleanup",
            "rollback_failed": "rollback_failed",
        }.get(status, "failed")
        freeze = _freeze_from_publish(
            publish,
            freeze=freeze_status,
            exit_code=0 if status == "passed" else 4,
        )
        report = validate_freeze_status_consistency(
            paper_manifest=_paper_manifest(tx="tx-old" if status in {"preparation_failed", "rolled_back"} else "tx1"),
            publish_status=publish,
            freeze_run_status=freeze,
            paper_manifest_present=True,
        )
        assert status in KNOWN_PUBLISH_STATUSES
        assert freeze_status in KNOWN_FREEZE_STATUSES
        assert freeze_status in KNOWN_FREEZE_COMPLETION_STATUSES
        if status in COMMITTED_PUBLISH_STATUSES | {"preparation_failed", "lock_conflict", "rolled_back", "rollback_failed"}:
            assert report["freeze_status_consistency_passed"] is True, report["errors"]


def test_successful_rollback_removes_failed_residue(tmp_path: Path):
    src = tmp_path / "staging" / "paper"
    src.mkdir(parents=True)
    dest = tmp_path / "formal" / "paper_artifact_manifest.json"
    dest.parent.mkdir(parents=True)
    dest.write_text(json.dumps(_paper_manifest(tx="tx-old")), encoding="utf-8")
    (src / "paper_artifact_manifest.json").write_text(
        json.dumps(_paper_manifest(tx="tx-new")), encoding="utf-8"
    )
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
    temp_path = dest.with_name(f".{dest.name}.publish_tmp_tx-new")
    backup_path = dest.with_name(f".{dest.name}.publish_bak_tx-new")
    failed_path = dest.with_name(f".{dest.name}.publish_failed_tx-new")
    assert not temp_path.exists()
    assert not backup_path.exists()
    assert not failed_path.exists()
    assert json.loads(dest.read_text(encoding="utf-8"))["transaction_id"] == "tx-old"


def test_other_transaction_residue_preserved_on_rollback(tmp_path: Path):
    src = tmp_path / "staging" / "paper"
    src.mkdir(parents=True)
    dest = tmp_path / "formal" / "paper_artifact_manifest.json"
    dest.parent.mkdir(parents=True)
    dest.write_text(json.dumps(_paper_manifest(tx="tx-old")), encoding="utf-8")
    (src / "paper_artifact_manifest.json").write_text(
        json.dumps(_paper_manifest(tx="tx-new")), encoding="utf-8"
    )
    other_failed = dest.with_name(".paper_artifact_manifest.json.publish_failed_tx-other")
    other_failed.write_text("other residue", encoding="utf-8")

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
    assert other_failed.exists()


def test_residue_delete_failure_marks_rollback_failed(tmp_path: Path):
    src = tmp_path / "staging" / "paper"
    src.mkdir(parents=True)
    dest = tmp_path / "formal" / "paper_artifact_manifest.json"
    dest.parent.mkdir(parents=True)
    dest.write_text(json.dumps(_paper_manifest(tx="tx-old")), encoding="utf-8")
    (src / "paper_artifact_manifest.json").write_text(
        json.dumps(_paper_manifest(tx="tx-new")), encoding="utf-8"
    )
    failed_path = dest.with_name(f".{dest.name}.publish_failed_tx-new")

    def validate_dest(path: Path) -> list[str]:
        if path == dest:
            return ["forced post-publish validation failure"]
        return []

    with patch(
        "fire_agent_demo.control_planes.evaluation.freeze.publish_validator._remove_path",
        side_effect=lambda path: (_ for _ in ()).throw(OSError("cannot delete"))
        if path == failed_path
        else None,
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


def test_rollback_failed_consistency_passes_when_mirrors_match():
    publish = _publish_status(tx="tx-new", status="rollback_failed")
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(tx="tx-old"),
        publish_status=publish,
        freeze_run_status=_freeze_from_publish(publish, freeze="rollback_failed", exit_code=4),
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is True


def test_rollback_failed_does_not_generate_receipt(tmp_path: Path):
    from fire_agent_demo.control_planes.evaluation.freeze.orchestration import _finalize_serialized_freeze_publish

    paper = tmp_path / "paper_artifact_manifest.json"
    paper.write_text(json.dumps(_paper_manifest(tx="tx-old")), encoding="utf-8")
    run_root = tmp_path / "run"
    run_root.mkdir()
    publish_report = _publish_status(tx="tx-new", status="rollback_failed")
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
        freeze_status="rollback_failed",
        freeze_completion_status="rollback_failed",
        exit_code=4,
    )
    assert exit_code == 4
    assert consistency["freeze_status_consistency_passed"] is True
    assert not (run_root / "freeze_completion_receipt.json").exists()


@pytest.mark.parametrize(
    "publish_status",
    ["preparation_failed", "rollback_failed", "rolled_back", "lock_conflict"],
)
def test_build_publish_report_has_standard_fields(publish_status: str):
    report = build_publish_report(
        transaction_id="tx-test",
        publish_status=publish_status,
        error="sample error",
    )
    for field in STANDARD_PUBLISH_REPORT_FIELDS:
        assert field in report, field
        if field.endswith("_warning") or field in {
            "publish_completed",
            "formal_artifacts_modified",
            "rollback_required",
            "rollback_attempted",
            "rollback_completed",
            "post_publish_validation_passed",
            "backup_paths_removed",
            "backup_cleanup_attempted",
            "backup_cleanup_completed",
            "lock_acquired",
            "lock_released",
        }:
            assert isinstance(report[field], bool), field


def test_preparation_failed_fallback_report_passes_consistency(tmp_path: Path):
    from fire_agent_demo.control_planes.evaluation.freeze.orchestration import _finalize_serialized_freeze_publish

    paper = tmp_path / "paper_artifact_manifest.json"
    paper.write_text(json.dumps(_paper_manifest(tx="tx-old")), encoding="utf-8")
    run_root = tmp_path / "run"
    run_root.mkdir()
    publish_report = build_publish_report(
        transaction_id="tx-new",
        publish_status="preparation_failed",
        error="preparation failed before swap",
    )
    publish_report["publish_attempted"] = True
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
        freeze_status="failed",
        freeze_completion_status="failed",
        exit_code=4,
    )
    assert exit_code == 4
    assert consistency["freeze_status_consistency_passed"] is True
    assert not any("missing" in err for err in consistency["errors"])


def test_rolled_back_invalid_paper_manifest_fails(tmp_path: Path):
    paper = tmp_path / "paper_artifact_manifest.json"
    paper.write_text("{not json", encoding="utf-8")
    publish = tmp_path / "publish_status.json"
    freeze = tmp_path / "freeze_run_status.json"
    pub = _publish_status(tx="tx-new", status="rolled_back")
    publish.write_text(json.dumps(pub), encoding="utf-8")
    freeze.write_text(json.dumps(_freeze_from_publish(pub, freeze="failed")), encoding="utf-8")
    report = validate_freeze_status_consistency_paths(
        paper_manifest_path=paper,
        publish_status_path=publish,
        freeze_run_status_path=freeze,
    )
    assert report["freeze_status_consistency_passed"] is False
    assert report["paper_manifest_present"] is True
    assert report["paper_manifest_valid"] is False


def test_uncommitted_missing_paper_emits_warning(tmp_path: Path):
    publish = tmp_path / "publish_status.json"
    freeze = tmp_path / "freeze_run_status.json"
    pub = _publish_status(tx="tx-new", status="preparation_failed")
    publish.write_text(json.dumps(pub), encoding="utf-8")
    freeze.write_text(json.dumps(_freeze_from_publish(pub, freeze="failed")), encoding="utf-8")
    report = validate_freeze_status_consistency_paths(
        paper_manifest_path=tmp_path / "missing_paper.json",
        publish_status_path=publish,
        freeze_run_status_path=freeze,
    )
    assert "paper_manifest_absent" in report.get("warnings", [])


def test_load_result_uses_payload_present_not_paper_manifest_present(tmp_path: Path):
    publish = tmp_path / "publish_status.json"
    freeze = tmp_path / "freeze_run_status.json"
    pub = _publish_status()
    publish.write_text(json.dumps(pub), encoding="utf-8")
    freeze.write_text(json.dumps(_freeze_from_publish(pub)), encoding="utf-8")
    report = validate_freeze_status_consistency_paths(
        paper_manifest_path=tmp_path / "paper_artifact_manifest.json",
        publish_status_path=publish,
        freeze_run_status_path=freeze,
    )
    assert "payload_present" in report["file_load_status"]["publish_status"]
    assert "paper_manifest_present" not in report["file_load_status"]["publish_status"]
    assert "paper_manifest_present" in report
