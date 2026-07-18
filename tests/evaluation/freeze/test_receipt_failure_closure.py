"""Receipt failure closure, portable paths, and I/O safety tests."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from fire_agent_demo.control_planes.evaluation.freeze.freeze_status_consistency_validator import (
    FreezeReceiptWriteError,
    read_bound_file,
    validate_freeze_completion_receipt,
    validate_freeze_receipt_evidence_bundle,
    validate_freeze_status_consistency_paths,
    write_freeze_completion_receipt,
    write_freeze_completion_receipt_validation_report,
)
from fire_agent_demo.control_planes.evaluation.freeze.orchestration import (
    _apply_receipt_validation_outcome,
    _finalize_serialized_freeze_publish,
    _mirror_publish_fields,
)


def _publish_status(*, tx: str = "tx1") -> dict:
    return {
        "transaction_id": tx,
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
        "lock_acquired": True,
        "lock_released": True,
        "lock_release_error": None,
        "lock_warning": False,
    }


def _paper_manifest(*, tx: str = "tx1") -> dict:
    return {
        "publish_transaction_id": tx,
        "transaction_id": tx,
        "artifact_validation_status": "passed",
        "publish_status": "not_started",
        "freeze_status": "pending",
        "freeze_completion_status": "pending",
    }


def _consistency_report(*, tx: str = "tx1") -> dict:
    return {
        "freeze_status_consistency_passed": True,
        "validated_from_disk": True,
        "transaction_id": tx,
        "errors": [],
    }


def _layout(tmp_path: Path) -> dict[str, Path]:
    repo_root = tmp_path / "repo"
    run_root = tmp_path / "run"
    repo_root.mkdir(parents=True)
    run_root.mkdir(parents=True)
    paper = repo_root / "paper_artifact_manifest.json"
    publish = run_root / "publish_status.json"
    freeze = run_root / "freeze_run_status.json"
    consistency = run_root / "freeze_status_consistency_validator.json"
    receipt = run_root / "freeze_completion_receipt.json"
    return {
        "repo_root": repo_root,
        "run_root": run_root,
        "paper": paper,
        "publish": publish,
        "freeze": freeze,
        "consistency": consistency,
        "receipt": receipt,
    }


def _write_success_bundle(paths: dict[str, Path], *, tx: str = "tx1") -> None:
    freeze_payload = {
        **_publish_status(tx=tx),
        "freeze_status": "passed",
        "freeze_completion_status": "passed",
        "exit_code": 0,
    }
    paths["paper"].write_text(json.dumps(_paper_manifest(tx=tx), indent=2) + "\n", encoding="utf-8")
    paths["publish"].write_text(json.dumps(_publish_status(tx=tx), indent=2) + "\n", encoding="utf-8")
    paths["freeze"].write_text(json.dumps(freeze_payload, indent=2) + "\n", encoding="utf-8")
    paths["consistency"].write_text(
        json.dumps(_consistency_report(tx=tx), indent=2) + "\n", encoding="utf-8"
    )
    write_freeze_completion_receipt(
        paths["receipt"],
        transaction_id=tx,
        artifact_manifest_path=paths["paper"],
        publish_status_path=paths["publish"],
        freeze_run_status_path=paths["freeze"],
        consistency_path=paths["consistency"],
        freeze_status_consistency_passed=True,
        freeze_completion_status="passed",
        source_commit_sha="abc1234",
        repo_root=paths["repo_root"],
        run_root=paths["run_root"],
    )


def test_finalize_receipt_failure_rewrites_consistency(tmp_path: Path, monkeypatch):
    paper = tmp_path / "paper_artifact_manifest.json"
    paper.write_text(json.dumps(_paper_manifest()), encoding="utf-8")
    run_root = tmp_path / "run"
    run_root.mkdir()

    def _fail_validation(**kwargs):
        return {
            "validation_passed": False,
            "receipt_present": True,
            "receipt_valid_json": True,
            "schema_valid": True,
            "transaction_id_matches": True,
            "source_commit_matches": True,
            "artifact_manifest_sha_matches": False,
            "publish_status_sha_matches": True,
            "freeze_run_status_sha_matches": True,
            "consistency_report_sha_matches": True,
            "errors": ["artifact manifest sha256 mismatch"],
        }

    monkeypatch.setattr(
        "fire_agent_demo.control_planes.evaluation.freeze.orchestration.validate_freeze_completion_receipt",
        _fail_validation,
    )
    exit_code, consistency = _finalize_serialized_freeze_publish(
        run_root=run_root,
        paper_manifest_path=paper,
        publish_report=_publish_status(),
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
    assert exit_code == 4
    assert not (run_root / "freeze_completion_receipt.json").exists()
    assert (run_root / "freeze_completion_receipt_validation.json").is_file()
    freeze_payload = json.loads((run_root / "freeze_run_status.json").read_text(encoding="utf-8"))
    assert freeze_payload["freeze_status"] == "failed_receipt_validation"
    assert freeze_payload["freeze_completion_status"] == "failed_receipt_validation"
    assert freeze_payload["publish_status"] == "passed"
    assert freeze_payload["publish_completed"] is True
    assert freeze_payload["exit_code"] == 4
    disk_consistency = json.loads(
        (run_root / "freeze_status_consistency_validator.json").read_text(encoding="utf-8")
    )
    assert disk_consistency["freeze_status_consistency_passed"] is False
    assert consistency["freeze_status_consistency_passed"] is False
    report = _assert_failure_context_aligned(
        {
            "run_root": run_root,
            "consistency": run_root / "freeze_status_consistency_validator.json",
        },
        consistency,
        execution_class="formal",
        source_tree_clean_at_start=True,
        behind_main=0,
    )
    assert report["failure_validation_report_schema_valid"] is True
    assert report["failure_validation_report_schema_errors"] == []


def test_receipt_uses_relative_paths(tmp_path: Path):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    receipt = json.loads(paths["receipt"].read_text(encoding="utf-8"))
    assert receipt["artifact_manifest_path"] == "paper_artifact_manifest.json"
    assert receipt["publish_status_path"] == "publish_status.json"
    assert not Path(receipt["artifact_manifest_path"]).is_absolute()


def test_receipt_validates_after_run_root_move(tmp_path: Path):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    moved_root = tmp_path / "moved_run"
    paths["run_root"].rename(moved_root)
    result = validate_freeze_completion_receipt(
        receipt_path=moved_root / "freeze_completion_receipt.json",
        repo_root=paths["repo_root"],
        run_root=moved_root,
        expected_artifact_manifest_path=paths["repo_root"] / "paper_artifact_manifest.json",
        expected_publish_status_path=moved_root / "publish_status.json",
        expected_freeze_run_status_path=moved_root / "freeze_run_status.json",
        expected_consistency_report_path=moved_root / "freeze_status_consistency_validator.json",
        expected_transaction_id="tx1",
        expected_source_commit_sha="abc1234",
    )
    assert result["validation_passed"] is True


def test_absolute_path_rejected_by_default(tmp_path: Path):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    receipt = json.loads(paths["receipt"].read_text(encoding="utf-8"))
    receipt["publish_status_path"] = str(paths["publish"].resolve()).replace("\\", "/")
    receipt["bound_artifacts"]["publish_status"]["path"] = receipt["publish_status_path"]
    paths["receipt"].write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    result = validate_freeze_completion_receipt(
        receipt_path=paths["receipt"],
        repo_root=paths["repo_root"],
        run_root=paths["run_root"],
        expected_artifact_manifest_path=paths["paper"],
    )
    assert result["validation_passed"] is False
    assert any("absolute path rejected" in err for err in result["errors"])


def test_path_traversal_rejected(tmp_path: Path):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    receipt = json.loads(paths["receipt"].read_text(encoding="utf-8"))
    receipt["publish_status_path"] = "../publish_status.json"
    receipt["bound_artifacts"]["publish_status"]["path"] = "../publish_status.json"
    paths["receipt"].write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    result = validate_freeze_completion_receipt(
        receipt_path=paths["receipt"],
        repo_root=paths["repo_root"],
        run_root=paths["run_root"],
        expected_artifact_manifest_path=paths["paper"],
    )
    assert result["validation_passed"] is False
    assert any("traversal" in err for err in result["errors"])


def test_duplicate_path_mismatch_fails(tmp_path: Path):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    receipt = json.loads(paths["receipt"].read_text(encoding="utf-8"))
    receipt["publish_status_path"] = "other_publish.json"
    paths["receipt"].write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    result = validate_freeze_completion_receipt(
        receipt_path=paths["receipt"],
        repo_root=paths["repo_root"],
        run_root=paths["run_root"],
        expected_artifact_manifest_path=paths["paper"],
    )
    assert result["validation_passed"] is False
    assert any("path fields disagree" in err for err in result["errors"])


def test_schema_version_invalid_fails(tmp_path: Path):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    receipt = json.loads(paths["receipt"].read_text(encoding="utf-8"))
    receipt["schema_version"] = "wrong"
    paths["receipt"].write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    result = validate_freeze_completion_receipt(
        receipt_path=paths["receipt"],
        repo_root=paths["repo_root"],
        run_root=paths["run_root"],
        expected_artifact_manifest_path=paths["paper"],
    )
    assert result["validation_passed"] is False
    assert result["schema_valid"] is False


def test_transaction_ids_must_match_in_receipt(tmp_path: Path):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    receipt = json.loads(paths["receipt"].read_text(encoding="utf-8"))
    receipt["publish_transaction_id"] = "tx-other"
    paths["receipt"].write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    result = validate_freeze_completion_receipt(
        receipt_path=paths["receipt"],
        repo_root=paths["repo_root"],
        run_root=paths["run_root"],
        expected_artifact_manifest_path=paths["paper"],
    )
    assert result["validation_passed"] is False
    assert any("must match" in err for err in result["errors"])


def test_writer_missing_consistency_raises(tmp_path: Path):
    paths = _layout(tmp_path)
    paths["paper"].write_text(json.dumps(_paper_manifest()), encoding="utf-8")
    paths["publish"].write_text(json.dumps(_publish_status()), encoding="utf-8")
    paths["freeze"].write_text(
        json.dumps({**_publish_status(), "freeze_status": "passed", "exit_code": 0}),
        encoding="utf-8",
    )
    with pytest.raises(FreezeReceiptWriteError):
        write_freeze_completion_receipt(
            paths["receipt"],
            transaction_id="tx1",
            artifact_manifest_path=paths["paper"],
            publish_status_path=paths["publish"],
            freeze_run_status_path=paths["freeze"],
            consistency_path=paths["consistency"],
            freeze_status_consistency_passed=True,
            freeze_completion_status="passed",
            source_commit_sha="abc1234",
            repo_root=paths["repo_root"],
            run_root=paths["run_root"],
        )


def test_read_bound_file_uses_single_bytes(tmp_path: Path):
    path = tmp_path / "payload.json"
    path.write_text('{"ok": true}', encoding="utf-8")
    first = read_bound_file(path)
    path.write_text('{"ok": false}', encoding="utf-8")
    second = read_bound_file(path)
    assert first.sha256 != second.sha256
    assert first.payload == {"ok": True}


def test_validator_structured_permission_error(tmp_path: Path):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)

    def _deny_read(self, *args, **kwargs):
        if str(self).endswith("publish_status.json"):
            raise PermissionError("denied")
        return orig_open(self, *args, **kwargs)

    orig_open = Path.open
    with patch.object(Path, "open", _deny_read):
        result = validate_freeze_completion_receipt(
            receipt_path=paths["receipt"],
            repo_root=paths["repo_root"],
            run_root=paths["run_root"],
            expected_artifact_manifest_path=paths["paper"],
        )
    assert result["validation_passed"] is False
    assert any("unreadable" in err for err in result["errors"])


def test_validation_report_writer(tmp_path: Path):
    report_path = tmp_path / "freeze_completion_receipt_validation.json"
    payload = {"validation_passed": False, "errors": ["forced"]}
    write_freeze_completion_receipt_validation_report(report_path, payload)
    assert json.loads(report_path.read_text(encoding="utf-8")) == payload


@pytest.mark.parametrize(
    ("behind_main", "source_tree_clean_at_start"),
    [
        (None, True),
        (1, True),
        (0, False),
    ],
)
def test_failure_report_persists_authoritative_context_variants(
    tmp_path: Path,
    behind_main: int | None,
    source_tree_clean_at_start: bool,
):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    publish_report = _publish_status()
    exit_code, consistency = _apply_receipt_validation_outcome(
        run_root=paths["run_root"],
        repo_root=paths["repo_root"],
        paper_manifest_path=paths["paper"],
        publish_status_path=paths["publish"],
        freeze_run_status_path=paths["freeze"],
        consistency_path=paths["consistency"],
        receipt_path=paths["receipt"],
        receipt_validation_path=paths["run_root"] / "freeze_completion_receipt_validation.json",
        receipt_validation={
            "validation_passed": False,
            "errors": ["forced early receipt validation failure"],
        },
        publish_report=publish_report,
        execution_class="formal",
        source_commit_sha="abc1234",
        behind_main=behind_main,
        source_tree_clean_at_start=source_tree_clean_at_start,
        staging_used=True,
        atomic_publish_used=True,
        final_mirror=_mirror_publish_fields(publish_report),
        prior_consistency=json.loads(paths["consistency"].read_text(encoding="utf-8")),
    )
    assert exit_code == 4
    report = _assert_failure_context_aligned(
        paths,
        consistency,
        execution_class="formal",
        source_tree_clean_at_start=source_tree_clean_at_start,
        behind_main=behind_main,
    )
    assert report["failure_validation_report_schema_valid"] is True
    assert report["failure_validation_report_schema_errors"] == []


def test_failure_report_overrides_conflicting_payload_context(tmp_path: Path):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    publish_report = _publish_status()
    exit_code, consistency = _apply_receipt_validation_outcome(
        run_root=paths["run_root"],
        repo_root=paths["repo_root"],
        paper_manifest_path=paths["paper"],
        publish_status_path=paths["publish"],
        freeze_run_status_path=paths["freeze"],
        consistency_path=paths["consistency"],
        receipt_path=paths["receipt"],
        receipt_validation_path=paths["run_root"] / "freeze_completion_receipt_validation.json",
        receipt_validation={
            "validation_passed": False,
            "errors": ["forced early receipt validation failure"],
            "execution_class": "engineering",
            "source_tree_clean_at_start": False,
            "behind_main": 99,
        },
        publish_report=publish_report,
        execution_class="formal",
        source_commit_sha="abc1234",
        behind_main=0,
        source_tree_clean_at_start=True,
        staging_used=True,
        atomic_publish_used=True,
        final_mirror=_mirror_publish_fields(publish_report),
        prior_consistency=json.loads(paths["consistency"].read_text(encoding="utf-8")),
    )
    assert exit_code == 4
    _assert_failure_context_aligned(
        paths,
        consistency,
        execution_class="formal",
        source_tree_clean_at_start=True,
        behind_main=0,
    )


def _validate_bundle(paths: dict[str, Path], **kwargs):
    return validate_freeze_completion_receipt(
        receipt_path=paths["receipt"],
        repo_root=paths["repo_root"],
        run_root=paths["run_root"],
        expected_artifact_manifest_path=paths["paper"],
        expected_publish_status_path=paths["publish"],
        expected_freeze_run_status_path=paths["freeze"],
        expected_consistency_report_path=paths["consistency"],
        **kwargs,
    )


def _validate_evidence_bundle(paths: dict[str, Path], **kwargs):
    return validate_freeze_receipt_evidence_bundle(
        receipt_path=paths["receipt"],
        receipt_validation_path=paths["run_root"] / "freeze_completion_receipt_validation.json",
        repo_root=paths["repo_root"],
        run_root=paths["run_root"],
        expected_artifact_manifest_path=paths["paper"],
        expected_publish_status_path=paths["publish"],
        expected_freeze_run_status_path=paths["freeze"],
        expected_consistency_report_path=paths["consistency"],
        expected_transaction_id="tx1",
        expected_source_commit_sha="abc1234",
        **kwargs,
    )


def _assert_failure_context_aligned(
    paths: dict[str, Path],
    consistency: dict,
    *,
    execution_class: str,
    source_tree_clean_at_start: bool,
    behind_main: int | None,
) -> dict:
    report_path = paths["run_root"] / "freeze_completion_receipt_validation.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    disk_consistency = json.loads(paths["consistency"].read_text(encoding="utf-8"))
    assert disk_consistency == consistency
    for payload in (report, consistency["receipt_validation"], disk_consistency["receipt_validation"]):
        assert payload["execution_class"] == execution_class
        assert payload["source_tree_clean_at_start"] is source_tree_clean_at_start
        assert payload["behind_main"] == behind_main
        assert payload["validation_passed"] is False
        assert payload["receipt_evidence_complete"] is False
        assert payload["formal_receipt_evidence_complete"] is False
        assert payload["formal_eligible"] is False
    return report


def _failure_report_schema_payload(paths: dict[str, Path], **overrides) -> dict:
    from fire_agent_demo.control_planes.evaluation.freeze.freeze_status_consistency_validator import (
        build_receipt_validation_report_payload,
    )

    payload = build_receipt_validation_report_payload(
        {
            "validation_passed": False,
            "errors": ["forced failure"],
            "execution_class": "formal",
            "source_tree_clean_at_start": True,
            "behind_main": 0,
            "receipt_evidence_complete": False,
            "formal_receipt_evidence_complete": False,
            "formal_eligible": False,
        },
        receipt_path=paths["receipt"],
        run_root=paths["run_root"],
    )
    payload.update(overrides)
    return payload


def _validation_report_schema_result(
    paths: dict[str, Path],
    payload: dict,
    *,
    allow_legacy_report: bool = False,
) -> tuple[bool, list[str]]:
    from fire_agent_demo.control_planes.evaluation.freeze.freeze_status_consistency_validator import (
        _validate_validation_report_schema,
    )

    receipt_read = read_bound_file(paths["receipt"])
    return _validate_validation_report_schema(
        payload,
        receipt_path=paths["receipt"],
        run_root=paths["run_root"],
        receipt_bytes_sha256=receipt_read.sha256,
        allow_legacy_report=allow_legacy_report,
    )


@pytest.mark.parametrize(
    ("field", "expected_fragment"),
    [
        ("execution_class", "missing execution_class"),
        ("source_tree_clean_at_start", "missing source_tree_clean_at_start"),
        ("behind_main", "missing behind_main"),
    ],
)
def test_failure_report_schema_requires_context_fields_by_default(
    tmp_path: Path,
    field: str,
    expected_fragment: str,
):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    payload = _failure_report_schema_payload(paths)
    payload.pop(field)

    schema_ok, schema_errors = _validation_report_schema_result(paths, payload)
    assert schema_ok is False
    assert any(expected_fragment in err for err in schema_errors)

    legacy_ok, legacy_errors = _validation_report_schema_result(
        paths,
        payload,
        allow_legacy_report=True,
    )
    assert legacy_ok is True
    assert legacy_errors == []


@pytest.mark.parametrize("execution_class", ["formal", "engineering"])
def test_failure_report_schema_accepts_valid_execution_classes(
    tmp_path: Path,
    execution_class: str,
):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    payload = _failure_report_schema_payload(paths, execution_class=execution_class)
    schema_ok, schema_errors = _validation_report_schema_result(paths, payload)
    assert schema_ok is True
    assert schema_errors == []


@pytest.mark.parametrize(
    ("patch_payload", "expected_fragment"),
    [
        ({"execution_class": "training"}, "execution_class must be engineering or formal"),
        ({"source_tree_clean_at_start": "true"}, "source_tree_clean_at_start must be a bool"),
        ({"behind_main": True}, "behind_main must be a non-negative integer or null"),
        ({"behind_main": -1}, "behind_main must be a non-negative integer or null"),
        ({"behind_main": "0"}, "behind_main must be a non-negative integer or null"),
        ({"behind_main": 0.0}, "behind_main must be a non-negative integer or null"),
    ],
)
def test_failure_report_schema_rejects_invalid_context_types(
    tmp_path: Path,
    patch_payload: dict,
    expected_fragment: str,
):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    payload = _failure_report_schema_payload(paths, **patch_payload)
    schema_ok, schema_errors = _validation_report_schema_result(paths, payload)
    assert schema_ok is False
    assert any(expected_fragment in err for err in schema_errors)


def test_failure_report_schema_accepts_unknown_behind_main(tmp_path: Path):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    payload = _failure_report_schema_payload(paths, behind_main=None)
    schema_ok, schema_errors = _validation_report_schema_result(paths, payload)
    assert schema_ok is True
    assert schema_errors == []


def test_failure_report_schema_requires_failure_semantics(tmp_path: Path):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    payload = _failure_report_schema_payload(paths, validation_passed=True)
    schema_ok, schema_errors = _validation_report_schema_result(paths, payload)
    assert schema_ok is False
    assert any("successful receipt validation report must have errors=[]" in err for err in schema_errors)

    payload = _failure_report_schema_payload(paths, errors=[])
    schema_ok, schema_errors = _validation_report_schema_result(paths, payload)
    assert schema_ok is False
    assert any("failed receipt validation report must include errors" in err for err in schema_errors)


@pytest.mark.parametrize(
    "field",
    [
        "receipt_evidence_complete",
        "formal_receipt_evidence_complete",
        "formal_eligible",
    ],
)
def test_failure_report_schema_requires_failure_flags_false(tmp_path: Path, field: str):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    payload = _failure_report_schema_payload(paths)
    payload[field] = True
    schema_ok, schema_errors = _validation_report_schema_result(paths, payload)
    assert schema_ok is False
    assert any(f"failed validation report {field} must be false" in err for err in schema_errors)


def test_copied_publish_status_rejected_even_with_matching_sha(tmp_path: Path):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    copy_path = paths["run_root"] / "copied_publish_status.json"
    copy_path.write_bytes(paths["publish"].read_bytes())
    receipt = json.loads(paths["receipt"].read_text(encoding="utf-8"))
    receipt["publish_status_path"] = "copied_publish_status.json"
    receipt["bound_artifacts"]["publish_status"]["path"] = "copied_publish_status.json"
    paths["receipt"].write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    result = _validate_bundle(paths)
    assert result["validation_passed"] is False
    assert any("canonical file" in err for err in result["errors"])


def test_missing_consistency_transaction_id_fails(tmp_path: Path):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    consistency = json.loads(paths["consistency"].read_text(encoding="utf-8"))
    del consistency["transaction_id"]
    paths["consistency"].write_text(json.dumps(consistency, indent=2) + "\n", encoding="utf-8")
    write_freeze_completion_receipt(
        paths["receipt"],
        transaction_id="tx1",
        artifact_manifest_path=paths["paper"],
        publish_status_path=paths["publish"],
        freeze_run_status_path=paths["freeze"],
        consistency_path=paths["consistency"],
        freeze_status_consistency_passed=True,
        freeze_completion_status="passed",
        source_commit_sha="abc1234",
        repo_root=paths["repo_root"],
        run_root=paths["run_root"],
    )
    result = _validate_bundle(paths)
    assert result["validation_passed"] is False
    assert any("consistency report transaction_id missing" in err for err in result["errors"])


def test_generated_at_missing_schema_invalid(tmp_path: Path):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    receipt = json.loads(paths["receipt"].read_text(encoding="utf-8"))
    del receipt["generated_at"]
    paths["receipt"].write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    result = _validate_bundle(paths)
    assert result["header_schema_valid"] is False
    assert result["schema_valid"] is False
    assert result["validation_passed"] is False


def test_publish_status_invalid_utf8_structured(tmp_path: Path):
    paper = tmp_path / "paper.json"
    publish = tmp_path / "publish.json"
    freeze = tmp_path / "freeze.json"
    paper.write_text(json.dumps(_paper_manifest()), encoding="utf-8")
    publish.write_bytes(b"\xff\xfe")
    freeze.write_text(json.dumps({**_publish_status(), "freeze_status": "passed", "exit_code": 4}), encoding="utf-8")
    report = validate_freeze_status_consistency_paths(
        paper_manifest_path=paper,
        publish_status_path=publish,
        freeze_run_status_path=freeze,
    )
    assert report["validated_from_disk"] is True
    assert report["freeze_status_consistency_passed"] is False
    assert any("invalid UTF-8" in err for err in report["errors"])


def test_apply_outcome_report_write_failure_still_rewrites_state(tmp_path: Path, monkeypatch):
    paper = tmp_path / "paper_artifact_manifest.json"
    paper.write_text(json.dumps(_paper_manifest()), encoding="utf-8")
    run_root = tmp_path / "run"
    run_root.mkdir()
    publish_report = _publish_status()
    publish_path = run_root / "publish_status.json"
    publish_path.write_text(json.dumps(publish_report), encoding="utf-8")
    freeze_path = run_root / "freeze_run_status.json"
    freeze_path.write_text(
        json.dumps({**publish_report, "freeze_status": "passed", "exit_code": 0}),
        encoding="utf-8",
    )
    consistency_path = run_root / "freeze_status_consistency_validator.json"
    consistency_path.write_text(json.dumps(_consistency_report()), encoding="utf-8")
    receipt_path = run_root / "freeze_completion_receipt.json"
    receipt_path.write_text("{}", encoding="utf-8")
    validation = {"validation_passed": False, "errors": ["forced failure"]}

    monkeypatch.setattr(
        "fire_agent_demo.control_planes.evaluation.freeze.orchestration.try_write_freeze_completion_receipt_validation_report",
        lambda *_args, **_kwargs: (False, "PermissionError: denied"),
    )

    exit_code, consistency = _apply_receipt_validation_outcome(
        run_root=run_root,
        repo_root=tmp_path,
        paper_manifest_path=paper,
        publish_status_path=publish_path,
        freeze_run_status_path=freeze_path,
        consistency_path=consistency_path,
        receipt_path=receipt_path,
        receipt_validation_path=run_root / "freeze_completion_receipt_validation.json",
        receipt_validation=validation,
        publish_report=publish_report,
        execution_class="formal",
        source_commit_sha="abc1234",
        behind_main=0,
        source_tree_clean_at_start=True,
        staging_used=True,
        atomic_publish_used=True,
        final_mirror=_mirror_publish_fields(publish_report),
        prior_consistency={"freeze_status_consistency_passed": True},
    )
    assert exit_code == 4
    freeze_payload = json.loads(freeze_path.read_text(encoding="utf-8"))
    assert freeze_payload["freeze_status"] == "failed_receipt_validation"
    assert consistency["freeze_status_consistency_passed"] is False
    assert consistency["receipt_validation"]["receipt_validation_report_written"] is False
    assert "PermissionError" in consistency["receipt_validation"]["receipt_validation_report_error"]
    disk_consistency = json.loads(consistency_path.read_text(encoding="utf-8"))
    assert disk_consistency["receipt_validation"]["receipt_validation_report_written"] is False
    assert disk_consistency == consistency


def test_apply_outcome_unlink_failure_still_rewrites_state(tmp_path: Path, monkeypatch):
    paper = tmp_path / "paper_artifact_manifest.json"
    paper.write_text(json.dumps(_paper_manifest()), encoding="utf-8")
    run_root = tmp_path / "run"
    run_root.mkdir()
    publish_report = _publish_status()
    publish_path = run_root / "publish_status.json"
    publish_path.write_text(json.dumps(publish_report), encoding="utf-8")
    freeze_path = run_root / "freeze_run_status.json"
    freeze_path.write_text(
        json.dumps({**publish_report, "freeze_status": "passed", "exit_code": 0}),
        encoding="utf-8",
    )
    consistency_path = run_root / "freeze_status_consistency_validator.json"
    consistency_path.write_text(json.dumps(_consistency_report()), encoding="utf-8")
    receipt_path = run_root / "freeze_completion_receipt.json"
    receipt_path.write_text("{}", encoding="utf-8")
    validation = {"validation_passed": False, "errors": ["forced failure"]}

    monkeypatch.setattr(
        "fire_agent_demo.control_planes.evaluation.freeze.orchestration._safe_unlink_receipt",
        lambda _path: (False, "PermissionError: denied"),
    )

    exit_code, consistency = _apply_receipt_validation_outcome(
        run_root=run_root,
        repo_root=tmp_path,
        paper_manifest_path=paper,
        publish_status_path=publish_path,
        freeze_run_status_path=freeze_path,
        consistency_path=consistency_path,
        receipt_path=receipt_path,
        receipt_validation_path=run_root / "freeze_completion_receipt_validation.json",
        receipt_validation=validation,
        publish_report=publish_report,
        execution_class="formal",
        source_commit_sha="abc1234",
        behind_main=0,
        source_tree_clean_at_start=True,
        staging_used=True,
        atomic_publish_used=True,
        final_mirror=_mirror_publish_fields(publish_report),
        prior_consistency={"freeze_status_consistency_passed": True},
    )
    assert exit_code == 4
    assert receipt_path.is_file()
    assert consistency["receipt_validation"]["invalid_receipt_removed"] is False
    assert "PermissionError" in consistency["receipt_validation"]["invalid_receipt_removal_error"]
    assert json.loads(freeze_path.read_text(encoding="utf-8"))["freeze_status"] == "failed_receipt_validation"
    disk_consistency = json.loads(consistency_path.read_text(encoding="utf-8"))
    assert disk_consistency["receipt_validation"]["invalid_receipt_removed"] is False
    assert disk_consistency == consistency


def test_formal_success_report_write_failure_fails_closed(tmp_path: Path, monkeypatch):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    validation = _validate_bundle(paths)
    assert validation["validation_passed"] is True

    monkeypatch.setattr(
        "fire_agent_demo.control_planes.evaluation.freeze.orchestration.try_write_freeze_completion_receipt_validation_report",
        lambda *_args, **_kwargs: (False, "PermissionError: denied"),
    )

    publish_report = _publish_status()
    exit_code, consistency = _apply_receipt_validation_outcome(
        run_root=paths["run_root"],
        repo_root=paths["repo_root"],
        paper_manifest_path=paths["paper"],
        publish_status_path=paths["publish"],
        freeze_run_status_path=paths["freeze"],
        consistency_path=paths["consistency"],
        receipt_path=paths["receipt"],
        receipt_validation_path=paths["run_root"] / "freeze_completion_receipt_validation.json",
        receipt_validation=validation,
        publish_report=publish_report,
        execution_class="formal",
        source_commit_sha="abc1234",
        behind_main=0,
        source_tree_clean_at_start=True,
        staging_used=True,
        atomic_publish_used=True,
        final_mirror=_mirror_publish_fields(publish_report),
        prior_consistency={"freeze_status_consistency_passed": True},
    )
    assert exit_code == 4
    freeze_payload = json.loads(paths["freeze"].read_text(encoding="utf-8"))
    assert freeze_payload["freeze_status"] == "failed_receipt_validation"
    assert freeze_payload["exit_code"] == 4
    assert consistency["freeze_status_consistency_passed"] is False
    assert consistency["receipt_validation"]["receipt_validation_passed"] is True
    assert consistency["receipt_validation"]["formal_receipt_evidence_complete"] is False
    assert consistency["receipt_validation"]["receipt_validation_report_written"] is False
    assert any(
        "validation report could not be persisted" in err
        for err in consistency["receipt_validation"]["errors"]
    )
    disk_consistency = json.loads(paths["consistency"].read_text(encoding="utf-8"))
    assert disk_consistency["receipt_validation"]["formal_receipt_evidence_complete"] is False
    assert disk_consistency == consistency


def test_engineering_success_report_write_failure_allows_zero(tmp_path: Path, monkeypatch):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    validation = _validate_bundle(paths)

    monkeypatch.setattr(
        "fire_agent_demo.control_planes.evaluation.freeze.orchestration.try_write_freeze_completion_receipt_validation_report",
        lambda *_args, **_kwargs: (False, "PermissionError: denied"),
    )

    publish_report = _publish_status()
    exit_code, consistency = _apply_receipt_validation_outcome(
        run_root=paths["run_root"],
        repo_root=paths["repo_root"],
        paper_manifest_path=paths["paper"],
        publish_status_path=paths["publish"],
        freeze_run_status_path=paths["freeze"],
        consistency_path=paths["consistency"],
        receipt_path=paths["receipt"],
        receipt_validation_path=paths["run_root"] / "freeze_completion_receipt_validation.json",
        receipt_validation=validation,
        publish_report=publish_report,
        execution_class="engineering",
        source_commit_sha="abc1234",
        behind_main=0,
        source_tree_clean_at_start=False,
        staging_used=False,
        atomic_publish_used=False,
        final_mirror=_mirror_publish_fields(publish_report),
        prior_consistency={"freeze_status_consistency_passed": True},
    )
    assert exit_code == 0
    assert consistency["receipt_validation"]["formal_receipt_evidence_complete"] is False
    assert consistency["receipt_validation"]["formal_eligible"] is False
    assert consistency["receipt_validation"]["receipt_validation_report_written"] is False


def test_copied_freeze_run_status_rejected(tmp_path: Path):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    copy_path = paths["run_root"] / "copied_freeze_run_status.json"
    copy_path.write_bytes(paths["freeze"].read_bytes())
    receipt = json.loads(paths["receipt"].read_text(encoding="utf-8"))
    receipt["freeze_run_status_path"] = "copied_freeze_run_status.json"
    receipt["bound_artifacts"]["freeze_run_status"]["path"] = "copied_freeze_run_status.json"
    paths["receipt"].write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    result = _validate_bundle(paths)
    assert result["validation_passed"] is False
    assert any("canonical file" in err for err in result["errors"])


def test_copied_consistency_report_rejected(tmp_path: Path):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    copy_path = paths["run_root"] / "copied_consistency.json"
    copy_path.write_bytes(paths["consistency"].read_bytes())
    receipt = json.loads(paths["receipt"].read_text(encoding="utf-8"))
    receipt["freeze_status_consistency_path"] = "copied_consistency.json"
    receipt["bound_artifacts"]["consistency_report"]["path"] = "copied_consistency.json"
    paths["receipt"].write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    result = _validate_bundle(paths)
    assert result["validation_passed"] is False
    assert any("canonical file" in err for err in result["errors"])


def test_failure_path_persists_both_auxiliary_errors_to_disk(tmp_path: Path, monkeypatch):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    validation = {"validation_passed": False, "errors": ["forced failure"]}
    publish_report = _publish_status()

    monkeypatch.setattr(
        "fire_agent_demo.control_planes.evaluation.freeze.orchestration._safe_unlink_receipt",
        lambda _path: (False, "PermissionError: unlink denied"),
    )
    monkeypatch.setattr(
        "fire_agent_demo.control_planes.evaluation.freeze.orchestration.try_write_freeze_completion_receipt_validation_report",
        lambda *_args, **_kwargs: (False, "PermissionError: write denied"),
    )

    exit_code, consistency = _apply_receipt_validation_outcome(
        run_root=paths["run_root"],
        repo_root=paths["repo_root"],
        paper_manifest_path=paths["paper"],
        publish_status_path=paths["publish"],
        freeze_run_status_path=paths["freeze"],
        consistency_path=paths["consistency"],
        receipt_path=paths["receipt"],
        receipt_validation_path=paths["run_root"] / "freeze_completion_receipt_validation.json",
        receipt_validation=validation,
        publish_report=publish_report,
        execution_class="formal",
        source_commit_sha="abc1234",
        behind_main=0,
        source_tree_clean_at_start=True,
        staging_used=True,
        atomic_publish_used=True,
        final_mirror=_mirror_publish_fields(publish_report),
        prior_consistency={"freeze_status_consistency_passed": True},
    )
    assert exit_code == 4
    disk = json.loads(paths["consistency"].read_text(encoding="utf-8"))
    assert disk == consistency
    rv = disk["receipt_validation"]
    assert rv["invalid_receipt_removed"] is False
    assert "unlink denied" in rv["invalid_receipt_removal_error"]
    assert rv["receipt_validation_report_written"] is False
    assert "write denied" in rv["receipt_validation_report_error"]
    assert rv["formal_receipt_evidence_complete"] is False


def test_formal_success_with_evidence_bundle(tmp_path: Path):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    validation = _validate_bundle(paths)
    publish_report = _publish_status()
    prior_consistency = json.loads(paths["consistency"].read_text(encoding="utf-8"))
    consistency_bytes_before = paths["consistency"].read_bytes()
    exit_code, outcome = _apply_receipt_validation_outcome(
        run_root=paths["run_root"],
        repo_root=paths["repo_root"],
        paper_manifest_path=paths["paper"],
        publish_status_path=paths["publish"],
        freeze_run_status_path=paths["freeze"],
        consistency_path=paths["consistency"],
        receipt_path=paths["receipt"],
        receipt_validation_path=paths["run_root"] / "freeze_completion_receipt_validation.json",
        receipt_validation=validation,
        publish_report=publish_report,
        execution_class="formal",
        source_commit_sha="abc1234",
        behind_main=0,
        source_tree_clean_at_start=True,
        staging_used=True,
        atomic_publish_used=True,
        final_mirror=_mirror_publish_fields(publish_report),
        prior_consistency=prior_consistency,
    )
    assert exit_code == 0
    assert outcome["evidence_bundle"]["evidence_bundle_valid"] is True
    assert outcome["final_receipt_revalidation"]["validation_passed"] is True
    assert outcome["final_bundle_revalidation"]["evidence_bundle_valid"] is True
    report_path = paths["run_root"] / "freeze_completion_receipt_validation.json"
    report_bytes_after = report_path.read_bytes()
    report = json.loads(report_bytes_after.decode("utf-8"))
    receipt_sha = read_bound_file(paths["receipt"]).sha256
    assert report["receipt_path"] == "freeze_completion_receipt.json"
    assert report["receipt_sha256"] == receipt_sha
    assert report["validation_report_type"] == "fireagent_freeze_completion_receipt_validation_v1"
    assert report["evidence_closure_phase"] == "final_candidate"
    assert report["validation_passed"] is True
    assert report["errors"] == []
    assert report["initial_evidence_bundle_valid"] is True
    assert report["final_receipt_revalidation_passed"] is True
    assert report["final_receipt_sha_bindings_passed"] is True
    assert report["final_bundle_revalidation_required"] is True
    assert report["receipt_evidence_candidate_complete"] is True
    assert "final_bundle_revalidation_passed" not in report
    assert "receipt_evidence_complete" not in report
    assert "formal_receipt_evidence_complete" not in report
    assert "formal_eligible" not in report
    assert outcome["receipt_validation"]["final_bundle_revalidation_passed"] is True
    assert outcome["receipt_validation"]["receipt_evidence_complete"] is True
    assert outcome["receipt_validation"]["formal_receipt_evidence_complete"] is True
    assert outcome["receipt_validation"]["formal_eligible"] is True
    from fire_agent_demo.control_planes.evaluation.freeze.freeze_status_consistency_validator import (
        validate_freeze_receipt_evidence_bundle,
    )

    rebundle = validate_freeze_receipt_evidence_bundle(
        receipt_path=paths["receipt"],
        receipt_validation_path=report_path,
        repo_root=paths["repo_root"],
        run_root=paths["run_root"],
        expected_artifact_manifest_path=paths["paper"],
        expected_publish_status_path=paths["publish"],
        expected_freeze_run_status_path=paths["freeze"],
        expected_consistency_report_path=paths["consistency"],
        expected_transaction_id="tx1",
        expected_source_commit_sha="abc1234",
    )
    assert rebundle["evidence_bundle_valid"] is True
    assert rebundle["receipt_evidence_complete"] is True
    assert rebundle["formal_receipt_evidence_complete"] is True
    assert rebundle["formal_eligible"] is True
    assert report_path.read_bytes() == report_bytes_after
    disk = json.loads(paths["consistency"].read_text(encoding="utf-8"))
    assert paths["consistency"].read_bytes() == consistency_bytes_before
    assert disk == prior_consistency
    assert "receipt_validation" not in disk
    assert "evidence_bundle" not in disk
    assert outcome["receipt_validation"]["formal_receipt_evidence_complete"] is True


def test_failure_path_retains_receipt_snapshot_after_deletion(tmp_path: Path):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    receipt_sha_before = read_bound_file(paths["receipt"]).sha256
    validation = {"validation_passed": False, "errors": ["forced failure"]}
    publish_report = _publish_status()
    exit_code, consistency = _apply_receipt_validation_outcome(
        run_root=paths["run_root"],
        repo_root=paths["repo_root"],
        paper_manifest_path=paths["paper"],
        publish_status_path=paths["publish"],
        freeze_run_status_path=paths["freeze"],
        consistency_path=paths["consistency"],
        receipt_path=paths["receipt"],
        receipt_validation_path=paths["run_root"] / "freeze_completion_receipt_validation.json",
        receipt_validation=validation,
        publish_report=publish_report,
        execution_class="formal",
        source_commit_sha="abc1234",
        behind_main=0,
        source_tree_clean_at_start=True,
        staging_used=True,
        atomic_publish_used=True,
        final_mirror=_mirror_publish_fields(publish_report),
        prior_consistency=json.loads(paths["consistency"].read_text(encoding="utf-8")),
    )
    assert exit_code == 4
    assert not paths["receipt"].is_file()
    report_path = paths["run_root"] / "freeze_completion_receipt_validation.json"
    if report_path.is_file():
        report = json.loads(report_path.read_text(encoding="utf-8"))
        assert report["receipt_sha256"] == receipt_sha_before
        assert report["transaction_id"] == "tx1"
        assert report["source_commit_sha"] == "abc1234"
    rv = consistency["receipt_validation"]
    assert rv["receipt_sha256"] == receipt_sha_before
    assert rv["transaction_id"] == "tx1"
    assert rv["source_commit_sha"] == "abc1234"


def test_finalize_post_receipt_and_bundle_still_valid(tmp_path: Path):
    from fire_agent_demo.control_planes.evaluation.freeze.freeze_status_consistency_validator import (
        validate_freeze_receipt_evidence_bundle,
    )

    paper = tmp_path / "paper_artifact_manifest.json"
    paper.write_text(json.dumps(_paper_manifest()), encoding="utf-8")
    run_root = tmp_path / "run"
    run_root.mkdir()
    publish_report = _publish_status()
    consistency_path = run_root / "freeze_status_consistency_validator.json"
    consistency_bytes_before = None
    exit_code, outcome = _finalize_serialized_freeze_publish(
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
    consistency_bytes_before = consistency_path.read_bytes()
    receipt_path = run_root / "freeze_completion_receipt.json"
    revalidation = validate_freeze_completion_receipt(
        receipt_path=receipt_path,
        repo_root=tmp_path,
        run_root=run_root,
        expected_artifact_manifest_path=paper,
        expected_publish_status_path=run_root / "publish_status.json",
        expected_freeze_run_status_path=run_root / "freeze_run_status.json",
        expected_consistency_report_path=consistency_path,
        expected_transaction_id="tx1",
        expected_source_commit_sha="abc1234",
    )
    assert revalidation["validation_passed"] is True
    assert revalidation["consistency_report_sha_matches"] is True
    bundle = validate_freeze_receipt_evidence_bundle(
        receipt_path=receipt_path,
        receipt_validation_path=run_root / "freeze_completion_receipt_validation.json",
        repo_root=tmp_path,
        run_root=run_root,
        expected_artifact_manifest_path=paper,
        expected_publish_status_path=run_root / "publish_status.json",
        expected_freeze_run_status_path=run_root / "freeze_run_status.json",
        expected_consistency_report_path=consistency_path,
        expected_transaction_id="tx1",
        expected_source_commit_sha="abc1234",
    )
    assert bundle["evidence_bundle_valid"] is True
    assert consistency_path.read_bytes() == consistency_bytes_before
    assert outcome["final_receipt_revalidation"]["validation_passed"] is True
    assert outcome["final_bundle_revalidation"]["evidence_bundle_valid"] is True


@pytest.mark.parametrize(
    ("report_patch", "expected_fragment"),
    [
        ({"validation_passed": True, "_drop_errors": True}, "validation report missing errors"),
        ({"validation_passed": True, "errors": "none"}, "validation report errors must be a list"),
        ({"validation_passed": True, "errors": ["forced failure"]}, "successful receipt validation report must have errors=[]"),
        ({"validation_passed": False, "errors": []}, "failed receipt validation report must include errors"),
    ],
)
def test_validation_report_errors_contract(tmp_path: Path, report_patch: dict, expected_fragment: str):
    from fire_agent_demo.control_planes.evaluation.freeze.freeze_status_consistency_validator import (
        _validate_validation_report_schema,
        build_receipt_validation_report_payload,
        validate_freeze_receipt_evidence_bundle,
        write_freeze_completion_receipt_validation_report,
    )

    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    validation = _validate_bundle(paths)
    payload = build_receipt_validation_report_payload(
        {
            **validation,
            "execution_class": "formal",
            "source_tree_clean_at_start": True,
            "behind_main": 0,
        },
        receipt_path=paths["receipt"],
        run_root=paths["run_root"],
    )
    drop_errors = report_patch.pop("_drop_errors", False)
    payload.update(report_patch)
    if drop_errors:
        payload.pop("errors", None)
    report_path = paths["run_root"] / "freeze_completion_receipt_validation.json"
    write_freeze_completion_receipt_validation_report(report_path, payload)
    receipt_read = read_bound_file(paths["receipt"])
    schema_ok, schema_errors = _validate_validation_report_schema(
        payload,
        receipt_path=paths["receipt"],
        run_root=paths["run_root"],
        receipt_bytes_sha256=receipt_read.sha256,
    )
    assert schema_ok is False
    assert any(expected_fragment in err for err in schema_errors)
    bundle = validate_freeze_receipt_evidence_bundle(
        receipt_path=paths["receipt"],
        receipt_validation_path=report_path,
        repo_root=paths["repo_root"],
        run_root=paths["run_root"],
        expected_artifact_manifest_path=paths["paper"],
        expected_publish_status_path=paths["publish"],
        expected_freeze_run_status_path=paths["freeze"],
        expected_consistency_report_path=paths["consistency"],
        expected_transaction_id="tx1",
        expected_source_commit_sha="abc1234",
    )
    assert bundle["evidence_bundle_valid"] is False


def test_engineering_success_formal_ineligible(tmp_path: Path):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    validation = _validate_bundle(paths)
    publish_report = _publish_status()
    exit_code, outcome = _apply_receipt_validation_outcome(
        run_root=paths["run_root"],
        repo_root=paths["repo_root"],
        paper_manifest_path=paths["paper"],
        publish_status_path=paths["publish"],
        freeze_run_status_path=paths["freeze"],
        consistency_path=paths["consistency"],
        receipt_path=paths["receipt"],
        receipt_validation_path=paths["run_root"] / "freeze_completion_receipt_validation.json",
        receipt_validation=validation,
        publish_report=publish_report,
        execution_class="engineering",
        source_commit_sha="abc1234",
        behind_main=0,
        source_tree_clean_at_start=False,
        staging_used=True,
        atomic_publish_used=True,
        final_mirror=_mirror_publish_fields(publish_report),
        prior_consistency=json.loads(paths["consistency"].read_text(encoding="utf-8")),
    )
    assert exit_code == 0
    assert outcome["receipt_validation"]["receipt_evidence_complete"] is True
    assert outcome["receipt_validation"]["formal_receipt_evidence_complete"] is False
    assert outcome["receipt_validation"]["formal_eligible"] is False
    report = json.loads(
        (paths["run_root"] / "freeze_completion_receipt_validation.json").read_text(encoding="utf-8")
    )
    assert report["execution_class"] == "engineering"
    assert "formal_eligible" not in report


def test_formal_behind_main_not_formal_eligible(tmp_path: Path):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    validation = _validate_bundle(paths)
    publish_report = _publish_status()
    exit_code, outcome = _apply_receipt_validation_outcome(
        run_root=paths["run_root"],
        repo_root=paths["repo_root"],
        paper_manifest_path=paths["paper"],
        publish_status_path=paths["publish"],
        freeze_run_status_path=paths["freeze"],
        consistency_path=paths["consistency"],
        receipt_path=paths["receipt"],
        receipt_validation_path=paths["run_root"] / "freeze_completion_receipt_validation.json",
        receipt_validation=validation,
        publish_report=publish_report,
        execution_class="formal",
        source_commit_sha="abc1234",
        behind_main=1,
        source_tree_clean_at_start=True,
        staging_used=True,
        atomic_publish_used=True,
        final_mirror=_mirror_publish_fields(publish_report),
        prior_consistency=json.loads(paths["consistency"].read_text(encoding="utf-8")),
    )
    assert exit_code == 4
    assert not paths["receipt"].exists()
    assert outcome["receipt_validation"]["observed_final_bundle_revalidation"]["evidence_bundle_valid"] is True
    assert outcome["receipt_validation"]["observed_final_bundle_revalidation"]["receipt_evidence_complete"] is True
    assert outcome["receipt_validation"]["observed_final_bundle_revalidation"]["formal_receipt_evidence_complete"] is True
    assert outcome["receipt_validation"]["observed_final_bundle_revalidation"]["formal_eligible"] is False
    assert outcome["receipt_validation"]["validation_passed"] is False
    assert outcome["receipt_validation"]["formal_eligible"] is False
    assert outcome["receipt_validation"]["receipt_evidence_failure_reason"] == "branch is behind main"
    report = json.loads(
        (paths["run_root"] / "freeze_completion_receipt_validation.json").read_text(encoding="utf-8")
    )
    assert report["validation_passed"] is False
    assert report["formal_eligible"] is False
    assert report["receipt_evidence_failure_reason"] == "branch is behind main"
    assert "final_bundle_revalidation_passed" not in report
    assert "receipt_evidence_candidate_complete" not in report


def test_formal_unknown_behind_main_fails_closed_but_bundle_valid(tmp_path: Path):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    validation = _validate_bundle(paths)
    publish_report = _publish_status()
    exit_code, outcome = _apply_receipt_validation_outcome(
        run_root=paths["run_root"],
        repo_root=paths["repo_root"],
        paper_manifest_path=paths["paper"],
        publish_status_path=paths["publish"],
        freeze_run_status_path=paths["freeze"],
        consistency_path=paths["consistency"],
        receipt_path=paths["receipt"],
        receipt_validation_path=paths["run_root"] / "freeze_completion_receipt_validation.json",
        receipt_validation=validation,
        publish_report=publish_report,
        execution_class="formal",
        source_commit_sha="abc1234",
        behind_main=None,
        source_tree_clean_at_start=True,
        staging_used=True,
        atomic_publish_used=True,
        final_mirror=_mirror_publish_fields(publish_report),
        prior_consistency=json.loads(paths["consistency"].read_text(encoding="utf-8")),
    )
    assert exit_code == 4
    assert outcome["receipt_validation"]["observed_final_bundle_revalidation"]["evidence_bundle_valid"] is True
    assert outcome["receipt_validation"]["observed_final_bundle_revalidation"]["receipt_evidence_complete"] is True
    assert outcome["receipt_validation"]["observed_final_bundle_revalidation"]["formal_receipt_evidence_complete"] is True
    assert outcome["receipt_validation"]["observed_final_bundle_revalidation"]["formal_eligible"] is False
    assert outcome["receipt_validation"]["receipt_evidence_failure_reason"] == "branch sync status unknown"
    report = json.loads(
        (paths["run_root"] / "freeze_completion_receipt_validation.json").read_text(encoding="utf-8")
    )
    assert report["validation_passed"] is False
    assert report["formal_eligible"] is False
    assert report["receipt_evidence_failure_reason"] == "branch sync status unknown"


def test_formal_dirty_start_bundle_valid_but_not_formal_eligible(tmp_path: Path):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    validation = _validate_bundle(paths)
    publish_report = _publish_status()
    exit_code, outcome = _apply_receipt_validation_outcome(
        run_root=paths["run_root"],
        repo_root=paths["repo_root"],
        paper_manifest_path=paths["paper"],
        publish_status_path=paths["publish"],
        freeze_run_status_path=paths["freeze"],
        consistency_path=paths["consistency"],
        receipt_path=paths["receipt"],
        receipt_validation_path=paths["run_root"] / "freeze_completion_receipt_validation.json",
        receipt_validation=validation,
        publish_report=publish_report,
        execution_class="formal",
        source_commit_sha="abc1234",
        behind_main=0,
        source_tree_clean_at_start=False,
        staging_used=True,
        atomic_publish_used=True,
        final_mirror=_mirror_publish_fields(publish_report),
        prior_consistency=json.loads(paths["consistency"].read_text(encoding="utf-8")),
    )
    assert exit_code == 4
    assert outcome["receipt_validation"]["observed_final_bundle_revalidation"]["evidence_bundle_valid"] is True
    assert outcome["receipt_validation"]["observed_final_bundle_revalidation"]["receipt_evidence_complete"] is True
    assert outcome["receipt_validation"]["observed_final_bundle_revalidation"]["formal_receipt_evidence_complete"] is True
    assert outcome["receipt_validation"]["observed_final_bundle_revalidation"]["formal_eligible"] is False
    assert outcome["receipt_validation"]["receipt_evidence_failure_reason"] == "source tree was not clean at start"


def test_engineering_unknown_behind_main_stays_formal_ineligible(tmp_path: Path):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    validation = _validate_bundle(paths)
    publish_report = _publish_status()
    exit_code, outcome = _apply_receipt_validation_outcome(
        run_root=paths["run_root"],
        repo_root=paths["repo_root"],
        paper_manifest_path=paths["paper"],
        publish_status_path=paths["publish"],
        freeze_run_status_path=paths["freeze"],
        consistency_path=paths["consistency"],
        receipt_path=paths["receipt"],
        receipt_validation_path=paths["run_root"] / "freeze_completion_receipt_validation.json",
        receipt_validation=validation,
        publish_report=publish_report,
        execution_class="engineering",
        source_commit_sha="abc1234",
        behind_main=None,
        source_tree_clean_at_start=False,
        staging_used=False,
        atomic_publish_used=False,
        final_mirror=_mirror_publish_fields(publish_report),
        prior_consistency=json.loads(paths["consistency"].read_text(encoding="utf-8")),
    )
    assert exit_code == 0
    assert outcome["final_bundle_revalidation"]["evidence_bundle_valid"] is True
    assert outcome["final_bundle_revalidation"]["receipt_evidence_complete"] is True
    assert outcome["final_bundle_revalidation"]["formal_receipt_evidence_complete"] is False
    assert outcome["final_bundle_revalidation"]["formal_eligible"] is False


@pytest.mark.parametrize("bad_behind", [-1, True])
def test_final_candidate_invalid_behind_main_schema_fails(tmp_path: Path, bad_behind):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    validation = _validate_bundle(paths)
    publish_report = _publish_status()
    exit_code, _outcome = _apply_receipt_validation_outcome(
        run_root=paths["run_root"],
        repo_root=paths["repo_root"],
        paper_manifest_path=paths["paper"],
        publish_status_path=paths["publish"],
        freeze_run_status_path=paths["freeze"],
        consistency_path=paths["consistency"],
        receipt_path=paths["receipt"],
        receipt_validation_path=paths["run_root"] / "freeze_completion_receipt_validation.json",
        receipt_validation=validation,
        publish_report=publish_report,
        execution_class="formal",
        source_commit_sha="abc1234",
        behind_main=0,
        source_tree_clean_at_start=True,
        staging_used=True,
        atomic_publish_used=True,
        final_mirror=_mirror_publish_fields(publish_report),
        prior_consistency=json.loads(paths["consistency"].read_text(encoding="utf-8")),
    )
    assert exit_code == 0
    report_path = paths["run_root"] / "freeze_completion_receipt_validation.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    report["behind_main"] = bad_behind
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    bundle = _validate_evidence_bundle(paths)
    assert bundle["evidence_bundle_valid"] is False
    assert bundle["formal_eligible"] is False
    assert any("behind_main must be a non-negative integer or null" in err for err in bundle["errors"])


@pytest.mark.parametrize(
    ("field", "expected_fragment"),
    [
        ("final_bundle_revalidation_passed", "must not self-certify final bundle validation"),
        ("formal_eligible", "must not self-certify formal eligibility"),
    ],
)
def test_final_candidate_self_certification_schema_fails(
    tmp_path: Path,
    field: str,
    expected_fragment: str,
):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    validation = _validate_bundle(paths)
    publish_report = _publish_status()
    exit_code, _outcome = _apply_receipt_validation_outcome(
        run_root=paths["run_root"],
        repo_root=paths["repo_root"],
        paper_manifest_path=paths["paper"],
        publish_status_path=paths["publish"],
        freeze_run_status_path=paths["freeze"],
        consistency_path=paths["consistency"],
        receipt_path=paths["receipt"],
        receipt_validation_path=paths["run_root"] / "freeze_completion_receipt_validation.json",
        receipt_validation=validation,
        publish_report=publish_report,
        execution_class="formal",
        source_commit_sha="abc1234",
        behind_main=0,
        source_tree_clean_at_start=True,
        staging_used=True,
        atomic_publish_used=True,
        final_mirror=_mirror_publish_fields(publish_report),
        prior_consistency=json.loads(paths["consistency"].read_text(encoding="utf-8")),
    )
    assert exit_code == 0
    report_path = paths["run_root"] / "freeze_completion_receipt_validation.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    report[field] = True
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    bundle = _validate_evidence_bundle(paths)
    assert bundle["evidence_bundle_valid"] is False
    assert bundle["formal_eligible"] is False
    assert any(expected_fragment in err for err in bundle["errors"])


def test_final_validator_failure_persists_failure_closure(tmp_path: Path, monkeypatch):
    import fire_agent_demo.control_planes.evaluation.freeze.orchestration as orchestration

    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    validation = _validate_bundle(paths)
    publish_report = _publish_status()
    original_validator = orchestration.validate_freeze_receipt_evidence_bundle
    calls = 0
    receipt_sha_before = read_bound_file(paths["receipt"]).sha256

    def _fail_final_bundle(**kwargs):
        nonlocal calls
        calls += 1
        result = original_validator(**kwargs)
        if calls == 2:
            return {
                **result,
                "evidence_bundle_valid": False,
                "receipt_evidence_complete": False,
                "formal_receipt_evidence_complete": False,
                "formal_eligible": False,
                "errors": ["forced final bundle failure"],
            }
        return result

    monkeypatch.setattr(
        "fire_agent_demo.control_planes.evaluation.freeze.orchestration.validate_freeze_receipt_evidence_bundle",
        _fail_final_bundle,
    )
    exit_code, outcome = _apply_receipt_validation_outcome(
        run_root=paths["run_root"],
        repo_root=paths["repo_root"],
        paper_manifest_path=paths["paper"],
        publish_status_path=paths["publish"],
        freeze_run_status_path=paths["freeze"],
        consistency_path=paths["consistency"],
        receipt_path=paths["receipt"],
        receipt_validation_path=paths["run_root"] / "freeze_completion_receipt_validation.json",
        receipt_validation=validation,
        publish_report=publish_report,
        execution_class="formal",
        source_commit_sha="abc1234",
        behind_main=0,
        source_tree_clean_at_start=True,
        staging_used=True,
        atomic_publish_used=True,
        final_mirror=_mirror_publish_fields(publish_report),
        prior_consistency=json.loads(paths["consistency"].read_text(encoding="utf-8")),
    )
    assert exit_code == 4
    freeze_payload = json.loads(paths["freeze"].read_text(encoding="utf-8"))
    assert freeze_payload["freeze_status"] == "failed_receipt_validation"
    assert freeze_payload["freeze_completion_status"] == "failed_receipt_validation"
    assert freeze_payload["exit_code"] == 4
    assert freeze_payload["publish_status"] == "passed"
    assert freeze_payload["publish_completed"] is True
    assert not paths["receipt"].exists()

    report = json.loads(
        (paths["run_root"] / "freeze_completion_receipt_validation.json").read_text(encoding="utf-8")
    )
    assert report["validation_passed"] is False
    assert report["errors"]
    assert report["receipt_evidence_failure_reason"] == "forced final bundle failure"
    assert report["receipt_sha256"] == receipt_sha_before
    assert report["transaction_id"] == "tx1"
    assert report["publish_transaction_id"] == "tx1"
    assert report["source_commit_sha"] == "abc1234"
    assert report["invalid_receipt_removal_attempted"] is True
    assert report["invalid_receipt_removed"] is True
    assert report["invalid_receipt_removal_error"] is None
    assert report["receipt_evidence_complete"] is False
    assert report["formal_receipt_evidence_complete"] is False
    assert report["formal_eligible"] is False
    assert report["failure_validation_report_schema_valid"] is True
    assert report["failure_validation_report_schema_errors"] == []
    assert "final_bundle_revalidation" not in report
    assert "observed_final_bundle_revalidation" in report
    assert "final_bundle_revalidation_passed" not in report
    assert "receipt_evidence_candidate_complete" not in report

    disk_consistency = json.loads(paths["consistency"].read_text(encoding="utf-8"))
    assert disk_consistency == outcome
    assert disk_consistency["freeze_status_consistency_passed"] is False
    assert disk_consistency["receipt_validation"]["validation_passed"] is False
    assert outcome["receipt_validation"]["receipt_evidence_failure_reason"] == "forced final bundle failure"


def test_failure_report_schema_errors_are_recorded(tmp_path: Path, monkeypatch):
    paths = _layout(tmp_path)
    _write_success_bundle(paths)
    validation = {"validation_passed": True, "errors": []}
    publish_report = _publish_status()

    monkeypatch.setattr(
        "fire_agent_demo.control_planes.evaluation.freeze.orchestration.build_receipt_validation_report_payload",
        lambda *args, **kwargs: {
            "validation_report_type": "wrong",
            "validated_at": "not-a-date",
            "receipt_path": "freeze_completion_receipt.json",
            "validation_passed": False,
            "errors": ["forced failure"],
        },
    )

    exit_code, consistency = _apply_receipt_validation_outcome(
        run_root=paths["run_root"],
        repo_root=paths["repo_root"],
        paper_manifest_path=paths["paper"],
        publish_status_path=paths["publish"],
        freeze_run_status_path=paths["freeze"],
        consistency_path=paths["consistency"],
        receipt_path=paths["receipt"],
        receipt_validation_path=paths["run_root"] / "freeze_completion_receipt_validation.json",
        receipt_validation=validation,
        publish_report=publish_report,
        execution_class="formal",
        source_commit_sha="abc1234",
        behind_main=0,
        source_tree_clean_at_start=True,
        staging_used=True,
        atomic_publish_used=True,
        final_mirror=_mirror_publish_fields(publish_report),
        prior_consistency=json.loads(paths["consistency"].read_text(encoding="utf-8")),
    )
    assert exit_code == 4
    rv = consistency["receipt_validation"]
    assert rv["validation_passed"] is False
    assert rv["failure_validation_report_schema_valid"] is False
    assert rv["failure_validation_report_schema_errors"]
    assert json.loads(paths["freeze"].read_text(encoding="utf-8"))["exit_code"] == 4


def test_formal_preflight_unknown_branch_sync_fails_closed(tmp_path: Path, monkeypatch, capsys):
    import fire_agent_demo.control_planes.evaluation.freeze.orchestration as orchestration

    monkeypatch.setattr(orchestration, "git_porcelain", lambda *, repo_root: [])
    monkeypatch.setattr(orchestration, "git_sha", lambda *, repo_root: "a" * 40)
    monkeypatch.setattr(orchestration, "behind_main_count", lambda *, repo_root: None)
    monkeypatch.setattr(orchestration, "run_preflight", lambda config_path, *, repo_root: [])
    code = orchestration.run_freeze(
        orchestration.FreezeOptions(
            config=tmp_path / "paper_v1.yaml",
            require_clean_start=True,
            preflight_only=True,
        ),
        repo_root=tmp_path,
    )
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert code != 0
    assert payload["preflight"] == "blocked"
    assert payload["reason"] == "branch_sync_status_unknown"
    assert payload["behind_main"] is None
    assert payload["formal_freeze_allowed"] is False
