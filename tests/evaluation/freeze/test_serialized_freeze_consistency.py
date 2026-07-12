"""Tests for serialized freeze status consistency and completion receipt."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fire_agent_demo.evaluation.freeze.freeze_status_consistency_validator import (
    validate_freeze_status_consistency,
    validate_freeze_status_consistency_paths,
    write_freeze_completion_receipt,
)
from fire_agent_demo.evaluation.freeze.orchestration import _finalize_serialized_freeze_publish
from fire_agent_demo.evaluation.freeze.publish_validator import (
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
    payload = {
        "transaction_id": tx,
        "publish_status": status,
        "publish_completed": status.startswith("passed"),
        "formal_artifacts_modified": status.startswith("passed"),
        "post_publish_validation_passed": status == "passed",
        "cleanup_warning": status == "passed_with_cleanup_warning",
        "lock_warning": status in {"passed_with_lock_warning", "passed_with_post_commit_warning"},
        "lock_released": status == "passed",
    }
    payload.update(overrides)
    return payload


def _freeze_status(*, tx: str = "tx1", freeze: str = "passed", **overrides) -> dict:
    payload = {
        "transaction_id": tx,
        "freeze_status": freeze,
        "freeze_completion_status": freeze,
        "publish_status": "passed",
        "publish_completed": True,
        "formal_artifacts_modified": True,
        "exit_code": 0 if freeze == "passed" else 4,
        "cleanup_warning": freeze == "failed_cleanup",
        "lock_warning": freeze == "failed_lock_cleanup",
        "lock_released": freeze not in {"failed_lock_cleanup"},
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


def test_missing_paper_transaction_id_fails():
    report = validate_freeze_status_consistency(
        paper_manifest={"artifact_validation_status": "passed"},
        publish_status=_publish_status(),
        freeze_run_status=_freeze_status(),
    )
    assert report["freeze_status_consistency_passed"] is False
    assert any("paper transaction_id missing" in err for err in report["errors"])


def test_missing_publish_transaction_id_fails():
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(),
        publish_status={"publish_status": "passed", "publish_completed": True},
        freeze_run_status=_freeze_status(),
    )
    assert report["freeze_status_consistency_passed"] is False
    assert any("publish transaction_id missing" in err for err in report["errors"])


def test_missing_freeze_transaction_id_fails():
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(),
        publish_status=_publish_status(),
        freeze_run_status={"freeze_status": "passed", "publish_status": "passed"},
    )
    assert report["freeze_status_consistency_passed"] is False
    assert any("freeze transaction_id missing" in err for err in report["errors"])


def test_transaction_id_mismatch_fails():
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(tx="tx1"),
        publish_status=_publish_status(tx="tx2"),
        freeze_run_status=_freeze_status(tx="tx1"),
    )
    assert report["freeze_status_consistency_passed"] is False


def test_passed_flow_consistency():
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(),
        publish_status=_publish_status(),
        freeze_run_status=_freeze_status(),
    )
    assert report["freeze_status_consistency_passed"] is True


def test_cleanup_warning_flow_consistency():
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(),
        publish_status=_publish_status(status="passed_with_cleanup_warning"),
        freeze_run_status=_freeze_status(
            freeze="failed_cleanup",
            cleanup_warning=True,
            lock_released=True,
            exit_code=4,
        ),
    )
    assert report["freeze_status_consistency_passed"] is True


def test_lock_warning_flow_consistency():
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(),
        publish_status=_publish_status(
            status="passed_with_lock_warning",
            lock_released=False,
        ),
        freeze_run_status=_freeze_status(
            freeze="failed_lock_cleanup",
            lock_warning=True,
            lock_released=False,
            exit_code=4,
        ),
    )
    assert report["freeze_status_consistency_passed"] is True


def test_rolled_back_flow_consistency():
    report = validate_freeze_status_consistency(
        paper_manifest=_paper_manifest(),
        publish_status={
            "transaction_id": "tx1",
            "publish_status": "rolled_back",
            "publish_completed": False,
            "formal_artifacts_modified": False,
        },
        freeze_run_status={
            "transaction_id": "tx1",
            "freeze_status": "failed",
            "freeze_completion_status": "failed",
            "publish_status": "rolled_back",
            "formal_artifacts_modified": False,
            "exit_code": 4,
        },
    )
    assert report["freeze_status_consistency_passed"] is True


def test_validate_from_disk_paths(tmp_path: Path):
    paper = tmp_path / "paper_artifact_manifest.json"
    publish = tmp_path / "publish_status.json"
    freeze = tmp_path / "freeze_run_status.json"
    paper.write_text(json.dumps(_paper_manifest()), encoding="utf-8")
    publish.write_text(json.dumps(_publish_status()), encoding="utf-8")
    freeze.write_text(json.dumps(_freeze_status()), encoding="utf-8")
    report = validate_freeze_status_consistency_paths(
        paper_manifest_path=paper,
        publish_status_path=publish,
        freeze_run_status_path=freeze,
    )
    assert report["validated_from_disk"] is True
    assert report["freeze_status_consistency_passed"] is True
    assert report["checked_paths"]["paper_manifest"]


def test_completion_receipt_only_on_final_pass(tmp_path: Path):
    receipt_path = tmp_path / "freeze_completion_receipt.json"
    write_freeze_completion_receipt(
        receipt_path,
        transaction_id="tx1",
        artifact_manifest_path=tmp_path / "paper_artifact_manifest.json",
        publish_status_path=tmp_path / "publish_status.json",
        freeze_run_status_path=tmp_path / "freeze_run_status.json",
        consistency_path=tmp_path / "freeze_status_consistency_validator.json",
        freeze_status_consistency_passed=True,
        freeze_completion_status="passed",
        source_commit_sha="abc123",
    )
    payload = json.loads(receipt_path.read_text(encoding="utf-8"))
    assert payload["freeze_completion_status"] == "passed"
    assert payload["freeze_status_consistency_passed"] is True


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
        source_commit_sha="abc",
        behind_main=0,
        source_tree_clean_at_start=True,
        staging_used=True,
        atomic_publish_used=True,
        freeze_status="pending",
        freeze_completion_status="pending",
        exit_code=0,
        require_final_pass=True,
    )
    assert exit_code == 0
    assert consistency["freeze_status_consistency_passed"] is True
    assert (run_root / "publish_status.json").is_file()
    assert (run_root / "freeze_run_status.json").is_file()
    assert (run_root / "freeze_status_consistency_validator.json").is_file()
    assert (run_root / "freeze_completion_receipt.json").is_file()
    freeze_payload = json.loads((run_root / "freeze_run_status.json").read_text(encoding="utf-8"))
    assert freeze_payload["freeze_status"] == "passed"
    assert freeze_payload["exit_code"] == 0


def test_finalize_warning_branch_writes_status_before_exit(tmp_path: Path):
    paper = tmp_path / "paper_artifact_manifest.json"
    paper.write_text(json.dumps(_paper_manifest()), encoding="utf-8")
    run_root = tmp_path / "run"
    run_root.mkdir()
    exit_code, consistency = _finalize_serialized_freeze_publish(
        run_root=run_root,
        paper_manifest_path=paper,
        publish_report=_publish_status(status="passed_with_cleanup_warning"),
        execution_class="formal",
        source_commit_sha="abc",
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
    assert (run_root / "freeze_status_consistency_validator.json").is_file()
    assert not (run_root / "freeze_completion_receipt.json").exists()


@pytest.mark.parametrize(
    "reason,reviewed,formal_mode,expect_available",
    [
        ("bundle_default_missing_source_sha", False, True, False),
        ("bundle_default_not_reviewed", True, True, False),
        ("bundle_default_invalid_snapshot", True, True, False),
    ],
)
def test_bundle_default_unavailable_cases(reason, reviewed, formal_mode, expect_available):
    from types import SimpleNamespace

    from fire_agent_demo.scenario_runner.inputs import resolve_bundle_default_dynamic_state

    snapshot = _valid_dynamic_snapshot() if reason != "bundle_default_invalid_snapshot" else {"bad": True}
    bundle_default = {
        "snapshot": snapshot,
        "source_sha256": "" if reason == "bundle_default_missing_source_sha" else "sha256:abc",
        "reviewed": reviewed,
    }
    if reason == "bundle_default_not_reviewed":
        bundle_default["reviewed"] = False
        bundle_default["source_sha256"] = "sha256:abc"
    bundle = SimpleNamespace(
        verified_default_dynamic_state=bundle_default,
        config=SimpleNamespace(
            dynamic_layer=SimpleNamespace(default_backend="none", allow_default_mock=False),
            safety=SimpleNamespace(real_world_execution_allowed=False),
        ),
    )
    result = resolve_bundle_default_dynamic_state(
        bundle, formal_mode=formal_mode, case_id="CASE_001"
    )
    assert result.available is expect_available
    assert reason in result.reasons


def test_bundle_default_valid_does_not_raise_unbound_local_error():
    from types import SimpleNamespace

    from fire_agent_demo.evaluation.resource_experiments.effective_contract import (
        audit_dynamic_state_coverage,
    )
    from fire_agent_demo.scenario_runner.inputs import (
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
    assert default.source_kind == "bundle_default"
    assert default.source_sha256 == "sha256:verified-default"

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
    assert coverage.coverage_passed is True
