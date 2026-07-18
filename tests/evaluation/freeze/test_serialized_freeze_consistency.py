"""Tests for serialized freeze status consistency and completion receipt."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from fire_agent_demo.control_planes.evaluation.freeze.freeze_status_consistency_validator import (
    COMMITTED_PUBLISH_STATUSES,
    validate_freeze_status_consistency,
    validate_freeze_status_consistency_paths,
    write_freeze_completion_receipt,
)
from fire_agent_demo.control_planes.evaluation.freeze.orchestration import _finalize_serialized_freeze_publish
from fire_agent_demo.control_planes.evaluation.freeze.publish_validator import (
    PublishMapping,
    transactional_publish_batch,
)


def _valid_dynamic_snapshot() -> dict:
    return {
        "schema_version": "fireagent-dynamic-state-v1",
        "source": "bundle_default",
        "timestamp": "2020-01-15T12:00:00Z",
        "is_realtime": False,
        "routes": {},
        "sensors": {},
        "equipment": {},
        "resources": {},
        "occupancy": {},
    }


def _paper_manifest(*, tx: str = "tx1", artifact_validation: str = "passed") -> dict:
    return {
        "publish_transaction_id": tx,
        "transaction_id": tx,
        "artifact_validation_status": artifact_validation,
        "publish_status": "not_started",
        "freeze_status": "pending",
        "freeze_completion_status": "pending",
    }


def _publish_status(*, tx: str = "tx1", status: str = "passed", **overrides) -> dict:
    committed = status in COMMITTED_PUBLISH_STATUSES
    payload = {
        "transaction_id": tx,
        "publish_status": status,
        "publish_attempted": status not in {"failed_preflight", "lock_conflict"},
        "prepared_count": 0,
        "swapped_count": 0,
        "validated_count": 0,
        "publish_completed": committed,
        "formal_artifacts_modified": committed,
        "rollback_attempted": status in {"rolled_back", "rollback_failed"},
        "rollback_completed": status == "rolled_back",
        "post_publish_validation_passed": status in COMMITTED_PUBLISH_STATUSES,
        "backup_cleanup_attempted": status
        in {"passed_with_cleanup_warning", "passed_with_post_commit_warning", "passed"},
        "backup_cleanup_completed": status == "passed",
        "backup_paths_removed": status == "passed",
        "cleanup_warning": status
        in {"passed_with_cleanup_warning", "passed_with_post_commit_warning"},
        "lock_warning": status in {"passed_with_lock_warning", "passed_with_post_commit_warning"},
        "lock_acquired": status not in {"failed_preflight", "lock_conflict"},
        "lock_released": status
        in {"passed", "passed_with_cleanup_warning", "rolled_back"},
        "lock_release_error": None,
    }
    if status == "rolled_back":
        payload.update(
            {
                "publish_completed": False,
                "formal_artifacts_modified": False,
                "rollback_attempted": True,
                "rollback_completed": True,
                "post_publish_validation_passed": False,
                "lock_released": True,
            }
        )
    elif status in {"preparation_failed", "lock_conflict", "failed_preflight"}:
        payload.update(
            {
                "publish_attempted": status != "failed_preflight",
                "publish_completed": False,
                "formal_artifacts_modified": False,
                "rollback_attempted": False,
                "rollback_completed": False,
                "post_publish_validation_passed": False,
                "cleanup_warning": False,
                "lock_warning": False,
                "lock_acquired": False,
                "lock_released": False,
                "backup_cleanup_attempted": False,
                "backup_cleanup_completed": False,
                "backup_paths_removed": False,
            }
        )
    elif status == "passed_with_lock_warning":
        payload.update(
            {
                "lock_released": False,
                "lock_release_error": "lock release failed",
            }
        )
    elif status == "passed_with_post_commit_warning":
        payload.update(
            {
                "lock_released": False,
                "lock_release_error": "lock release failed",
                "backup_cleanup_completed": False,
                "backup_paths_removed": False,
            }
        )
    elif status == "passed_with_cleanup_warning":
        payload.update(
            {
                "backup_cleanup_completed": False,
                "backup_paths_removed": False,
            }
        )
    elif status == "rollback_failed":
        payload.update(
            {
                "publish_completed": False,
                "formal_artifacts_modified": True,
                "rollback_attempted": True,
                "rollback_completed": False,
                "post_publish_validation_passed": False,
                "lock_released": False,
            }
        )
    payload.update(overrides)
    return payload


def _freeze_from_publish(
    publish: dict,
    *,
    freeze: str = "passed",
    **overrides,
) -> dict:
    payload = {
        "transaction_id": publish["transaction_id"],
        "freeze_status": freeze,
        "freeze_completion_status": freeze,
        "publish_status": publish["publish_status"],
        "publish_attempted": publish.get("publish_attempted", False),
        "publish_completed": publish["publish_completed"],
        "formal_artifacts_modified": publish["formal_artifacts_modified"],
        "rollback_attempted": publish["rollback_attempted"],
        "rollback_completed": publish["rollback_completed"],
        "post_publish_validation_passed": publish["post_publish_validation_passed"],
        "backup_cleanup_attempted": publish.get("backup_cleanup_attempted", False),
        "backup_cleanup_completed": publish.get("backup_cleanup_completed", False),
        "backup_paths_removed": publish.get("backup_paths_removed", False),
        "cleanup_warning": publish["cleanup_warning"],
        "lock_acquired": publish.get("lock_acquired", False),
        "lock_warning": publish["lock_warning"],
        "lock_released": publish["lock_released"],
        "lock_release_error": publish.get("lock_release_error"),
        "exit_code": 0 if freeze == "passed" else 4,
    }
    payload.update(overrides)
    return payload


def test_pre_publish_manifest_does_not_claim_freeze_passed():
    manifest = _paper_manifest()
    assert manifest["freeze_status"] == "pending"
    assert manifest["freeze_completion_status"] == "pending"
    assert manifest["publish_status"] == "not_started"
    assert manifest.get("artifact_validation_status") == "passed"
    assert manifest["freeze_status"] != "passed"


def test_missing_paper_transaction_id_fails_for_committed_publish():
    publish = _publish_status()
    report = validate_freeze_status_consistency(
        paper_manifest={"artifact_validation_status": "passed"},
        publish_status=publish,
        freeze_run_status=_freeze_from_publish(publish),
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is False
    assert any("paper transaction_id missing" in err for err in report["errors"])


def test_preparation_failed_does_not_require_paper_current_transaction_id():
    publish = _publish_status(tx="tx-new", status="preparation_failed")
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(tx="tx-old"),
        publish_status=publish,
        freeze_run_status=_freeze_from_publish(publish, freeze="failed"),
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is True


def test_lock_conflict_allows_old_paper_transaction_id():
    publish = _publish_status(tx="tx-new", status="lock_conflict")
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(tx="tx-old"),
        publish_status=publish,
        freeze_run_status=_freeze_from_publish(publish, freeze="failed"),
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is True


def test_rolled_back_allows_old_paper_transaction_id():
    publish = _publish_status(tx="tx-new", status="rolled_back")
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(tx="tx-old"),
        publish_status=publish,
        freeze_run_status=_freeze_from_publish(publish, freeze="failed"),
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is True


def test_rollback_failed_does_not_require_paper_transaction_match():
    publish = _publish_status(tx="tx-new", status="rollback_failed")
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(tx="tx-old"),
        publish_status=publish,
        freeze_run_status=_freeze_from_publish(publish, freeze="rollback_failed"),
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is True


def test_publish_freeze_transaction_id_mismatch_fails():
    publish = _publish_status(tx="tx1")
    freeze = _freeze_from_publish(publish)
    freeze["transaction_id"] = "tx2"
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(tx="tx1"),
        publish_status=publish,
        freeze_run_status=freeze,
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is False
    assert any("transaction_id mismatch" in err for err in report["errors"])


def test_passed_flow_consistency():
    publish = _publish_status()
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(),
        publish_status=publish,
        freeze_run_status=_freeze_from_publish(publish),
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is True


def test_cleanup_warning_requires_three_way_transaction_id():
    publish = _publish_status(status="passed_with_cleanup_warning")
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(),
        publish_status=publish,
        freeze_run_status=_freeze_from_publish(
            publish,
            freeze="failed_cleanup",
            cleanup_warning=True,
            exit_code=4,
        ),
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is True


def test_lock_warning_requires_three_way_transaction_id():
    publish = _publish_status(status="passed_with_lock_warning", lock_released=False)
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(),
        publish_status=publish,
        freeze_run_status=_freeze_from_publish(
            publish,
            freeze="failed_lock_cleanup",
            lock_warning=True,
            lock_released=False,
            exit_code=4,
        ),
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is True


def test_publish_completed_mirror_mismatch_fails():
    publish = _publish_status()
    freeze = _freeze_from_publish(publish)
    freeze["publish_completed"] = False
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(),
        publish_status=publish,
        freeze_run_status=freeze,
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is False
    assert any("publish_completed mismatch" in err for err in report["errors"])


def test_string_false_boolean_rejected():
    publish = _publish_status()
    publish["publish_completed"] = "false"
    freeze = _freeze_from_publish(publish)
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(),
        publish_status=publish,
        freeze_run_status=freeze,
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is False
    assert any("must be boolean" in err for err in report["errors"])


def test_validate_from_disk_paths(tmp_path: Path):
    paper = tmp_path / "paper_artifact_manifest.json"
    publish = tmp_path / "publish_status.json"
    freeze = tmp_path / "freeze_run_status.json"
    pub = _publish_status()
    paper.write_text(json.dumps(_paper_manifest()), encoding="utf-8")
    publish.write_text(json.dumps(pub), encoding="utf-8")
    freeze.write_text(json.dumps(_freeze_from_publish(pub)), encoding="utf-8")
    report = validate_freeze_status_consistency_paths(
        paper_manifest_path=paper,
        publish_status_path=publish,
        freeze_run_status_path=freeze,
    )
    assert report["validated_from_disk"] is True
    assert report["freeze_status_consistency_passed"] is True


def test_missing_publish_file_structured_failure(tmp_path: Path):
    paper = tmp_path / "paper_artifact_manifest.json"
    paper.write_text(json.dumps(_paper_manifest()), encoding="utf-8")
    report = validate_freeze_status_consistency_paths(
        paper_manifest_path=paper,
        publish_status_path=tmp_path / "missing_publish.json",
        freeze_run_status_path=tmp_path / "missing_freeze.json",
    )
    assert report["freeze_status_consistency_passed"] is False
    assert report["validated_from_disk"] is True
    assert any("publish_status" in err for err in report["errors"])


def test_invalid_json_structured_failure(tmp_path: Path):
    publish = tmp_path / "publish_status.json"
    freeze = tmp_path / "freeze_run_status.json"
    publish.write_text("{not json", encoding="utf-8")
    freeze.write_text("[]", encoding="utf-8")
    report = validate_freeze_status_consistency_paths(
        paper_manifest_path=None,
        publish_status_path=publish,
        freeze_run_status_path=freeze,
    )
    assert report["freeze_status_consistency_passed"] is False
    assert any("invalid JSON" in err or "must be object" in err for err in report["errors"])


def test_real_rollback_restores_old_paper_manifest_on_disk(tmp_path: Path):
    src = tmp_path / "staging" / "paper"
    src.mkdir(parents=True)
    dest = tmp_path / "formal" / "paper_artifact_manifest.json"
    dest.parent.mkdir(parents=True)
    dest.write_text(
        json.dumps(_paper_manifest(tx="tx-old"), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (src / "paper_artifact_manifest.json").write_text(
        json.dumps(_paper_manifest(tx="tx-new"), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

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
    assert json.loads(dest.read_text(encoding="utf-8"))["transaction_id"] == "tx-old"

    run_root = tmp_path / "run"
    run_root.mkdir()
    publish_path = run_root / "publish_status.json"
    publish_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    freeze_payload = _freeze_from_publish(report, freeze="failed")
    (run_root / "freeze_run_status.json").write_text(
        json.dumps(freeze_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    consistency = validate_freeze_status_consistency_paths(
        paper_manifest_path=dest,
        publish_status_path=publish_path,
        freeze_run_status_path=run_root / "freeze_run_status.json",
    )
    assert consistency["freeze_status_consistency_passed"] is True
    assert consistency["paper_manifest_present"] is True
    assert consistency["file_load_status"]["paper_manifest"]["payload_present"] is True


def test_finalize_preparation_failed_with_old_paper_manifest(tmp_path: Path):
    paper = tmp_path / "paper_artifact_manifest.json"
    paper.write_text(json.dumps(_paper_manifest(tx="tx-old")), encoding="utf-8")
    run_root = tmp_path / "run"
    run_root.mkdir()
    publish_report = _publish_status(tx="tx-new", status="preparation_failed")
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
    assert not (run_root / "freeze_completion_receipt.json").exists()


def test_finalize_serialized_pass_generates_receipt(tmp_path: Path):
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
    assert (run_root / "freeze_completion_receipt.json").is_file()
    assert (run_root / "freeze_completion_receipt_validation.json").is_file()
    assert consistency["evidence_bundle"]["evidence_bundle_valid"] is True


def test_finalize_warning_branch_writes_status_before_exit(tmp_path: Path):
    paper = tmp_path / "paper_artifact_manifest.json"
    paper.write_text(json.dumps(_paper_manifest()), encoding="utf-8")
    run_root = tmp_path / "run"
    run_root.mkdir()
    publish_report = _publish_status(status="passed_with_cleanup_warning")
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
        freeze_status="failed_cleanup",
        freeze_completion_status="failed_cleanup",
        exit_code=4,
    )
    assert exit_code == 4
    assert consistency["freeze_status_consistency_passed"] is True
    assert not (run_root / "freeze_completion_receipt.json").exists()


def test_publisher_uses_orchestration_transaction_id(tmp_path: Path):
    src = tmp_path / "staging" / "bundle"
    src.mkdir(parents=True)
    (src / "file.txt").write_text("v1", encoding="utf-8")
    dest = tmp_path / "formal" / "bundle"
    report = transactional_publish_batch(
        [PublishMapping(source=src, destination=dest, required=True)],
        use_lock=False,
        transaction_id="orchestration-tx-123",
    )
    assert report["transaction_id"] == "orchestration-tx-123"


def test_bundle_default_valid_does_not_raise_unbound_local_error():
    from types import SimpleNamespace

    from fire_agent_demo.control_planes.evaluation.resource_experiments.effective_contract import (
        audit_dynamic_state_coverage,
    )
    from fire_agent_demo.control_planes.scenario_runner.inputs import (
        resolve_bundle_default_dynamic_state,
        resolve_dynamic_state,
    )

    bundle = SimpleNamespace(
        verified_default_dynamic_state={
            "snapshot": _valid_dynamic_snapshot(),
            "source_sha256": "sha256:verified-default",
            "reviewed": True,
        },
        config=SimpleNamespace(
            dynamic_layer=SimpleNamespace(default_backend="none", allow_default_mock=False),
            safety=SimpleNamespace(real_world_execution_allowed=False),
        ),
    )
    default = resolve_bundle_default_dynamic_state(bundle, formal_mode=True, case_id="CASE_A")
    assert default.available is True
    snapshot, source_kind = resolve_dynamic_state(
        cli_state=None,
        row={"case_id": "CASE_A"},
        resource_bundle=bundle,
        case_id="CASE_A",
        formal_mode=True,
    )
    assert snapshot is not None
    assert source_kind == "bundle_default"
    coverage = audit_dynamic_state_coverage(
        cases=[{"case_id": "CASE_A"}, {"case_id": "CASE_B"}],
        resource_bundle=bundle,
        formal_mode=True,
        suppress_dynamic=False,
    )
    assert coverage.valid_dynamic_state_case_count == 2
    assert coverage.bundle_default_case_count == 2
