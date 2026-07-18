"""Freeze completion receipt SHA binding and validation tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fire_agent_demo.control_planes.evaluation.freeze.checksum_validator import sha256_file
from fire_agent_demo.control_planes.evaluation.freeze.freeze_status_consistency_validator import (
    FreezeReceiptWriteError,
    validate_freeze_completion_receipt,
    write_freeze_completion_receipt,
)
from fire_agent_demo.control_planes.evaluation.freeze.orchestration import _finalize_serialized_freeze_publish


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


def _freeze_run_status(*, tx: str = "tx1") -> dict:
    return {
        "transaction_id": tx,
        "freeze_status": "passed",
        "freeze_completion_status": "passed",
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
        "exit_code": 0,
    }


def _consistency_report(*, tx: str = "tx1") -> dict:
    return {
        "freeze_status_consistency_passed": True,
        "validated_from_disk": True,
        "transaction_id": tx,
        "errors": [],
    }


def _write_bound_files(
    root: Path,
    *,
    tx: str = "tx1",
    source_sha: str = "abc1234",
) -> dict[str, Path]:
    repo_root = root / "repo"
    run_root = root / "run"
    repo_root.mkdir(parents=True)
    run_root.mkdir(parents=True)
    paper = repo_root / "paper_artifact_manifest.json"
    publish = run_root / "publish_status.json"
    freeze = run_root / "freeze_run_status.json"
    consistency = run_root / "freeze_status_consistency_validator.json"
    receipt = run_root / "freeze_completion_receipt.json"
    freeze_payload = {**_freeze_run_status(tx=tx)}
    paper.write_text(json.dumps(_paper_manifest(tx=tx), indent=2) + "\n", encoding="utf-8")
    publish.write_text(json.dumps(_publish_status(tx=tx), indent=2) + "\n", encoding="utf-8")
    freeze.write_text(json.dumps(freeze_payload, indent=2) + "\n", encoding="utf-8")
    consistency.write_text(json.dumps(_consistency_report(tx=tx), indent=2) + "\n", encoding="utf-8")
    write_freeze_completion_receipt(
        receipt,
        transaction_id=tx,
        artifact_manifest_path=paper,
        publish_status_path=publish,
        freeze_run_status_path=freeze,
        consistency_path=consistency,
        freeze_status_consistency_passed=True,
        freeze_completion_status="passed",
        source_commit_sha=source_sha,
        repo_root=repo_root,
        run_root=run_root,
    )
    return {
        "repo_root": repo_root,
        "run_root": run_root,
        "paper": paper,
        "publish": publish,
        "freeze": freeze,
        "consistency": consistency,
        "receipt": receipt,
    }


def _validate(paths: dict[str, Path], **kwargs):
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


def test_receipt_valid_when_all_shas_match(tmp_path: Path):
    paths = _write_bound_files(tmp_path)
    result = _validate(paths, expected_transaction_id="tx1", expected_source_commit_sha="abc1234")
    assert result["validation_passed"] is True
    assert result["schema_valid"] is True
    assert result["header_schema_valid"] is True
    assert result["binding_schema_valid"] is True
    assert result["semantic_validation_passed"] is True
    assert result["publish_status_sha_matches"] is True
    assert result["freeze_run_status_sha_matches"] is True
    assert result["consistency_report_sha_matches"] is True
    assert result["errors"] == []


@pytest.mark.parametrize(
    ("bound_key", "match_field"),
    [
        ("paper", "artifact_manifest_sha_matches"),
        ("publish", "publish_status_sha_matches"),
        ("freeze", "freeze_run_status_sha_matches"),
        ("consistency", "consistency_report_sha_matches"),
    ],
)
def test_receipt_fails_when_bound_file_modified(
    tmp_path: Path, bound_key: str, match_field: str
):
    paths = _write_bound_files(tmp_path)
    bound_path = paths[bound_key]
    payload = json.loads(bound_path.read_text(encoding="utf-8"))
    payload["_tampered"] = True
    bound_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    result = _validate(paths)
    assert result["validation_passed"] is False
    assert result[match_field] is False
    assert any("sha256 mismatch" in err for err in result["errors"])


def test_receipt_missing_sha_field_fails(tmp_path: Path):
    paths = _write_bound_files(tmp_path)
    receipt = json.loads(paths["receipt"].read_text(encoding="utf-8"))
    del receipt["artifact_manifest_sha256"]
    bound = receipt["bound_artifacts"]["artifact_manifest"]
    del bound["sha256"]
    paths["receipt"].write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    result = _validate(paths)
    assert result["validation_passed"] is False
    assert any("missing flat sha256" in err or "missing bound sha256" in err for err in result["errors"])


def _set_receipt_sha(receipt: dict, *, bound_key: str, sha_key: str, value: str) -> None:
    receipt[sha_key] = value
    bound = receipt.get("bound_artifacts")
    if isinstance(bound, dict) and isinstance(bound.get(bound_key), dict):
        bound[bound_key]["sha256"] = value


def test_receipt_invalid_sha_length_fails(tmp_path: Path):
    paths = _write_bound_files(tmp_path)
    receipt = json.loads(paths["receipt"].read_text(encoding="utf-8"))
    _set_receipt_sha(receipt, bound_key="publish_status", sha_key="publish_status_sha256", value="abc")
    paths["receipt"].write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    result = _validate(paths)
    assert result["validation_passed"] is False
    assert any("invalid sha256 format" in err for err in result["errors"])


def test_receipt_non_hex_sha_fails(tmp_path: Path):
    paths = _write_bound_files(tmp_path)
    receipt = json.loads(paths["receipt"].read_text(encoding="utf-8"))
    _set_receipt_sha(
        receipt,
        bound_key="freeze_run_status",
        sha_key="freeze_run_status_sha256",
        value="g" * 64,
    )
    paths["receipt"].write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    result = _validate(paths)
    assert result["validation_passed"] is False
    assert any("invalid sha256 format" in err for err in result["errors"])


def test_receipt_bound_file_missing_fails(tmp_path: Path):
    paths = _write_bound_files(tmp_path)
    paths["publish"].unlink()
    result = _validate(paths)
    assert result["validation_passed"] is False
    assert any("file missing" in err or "unreadable" in err for err in result["errors"])


def test_receipt_invalid_json_fails(tmp_path: Path):
    paths = _write_bound_files(tmp_path)
    paths["receipt"].write_text("{not json", encoding="utf-8")
    result = _validate(paths)
    assert result["validation_passed"] is False
    assert result["receipt_valid_json"] is False


def test_receipt_top_level_list_fails(tmp_path: Path):
    paths = _write_bound_files(tmp_path)
    paths["receipt"].write_text("[]", encoding="utf-8")
    result = _validate(paths)
    assert result["validation_passed"] is False
    assert any("must be a JSON object" in err for err in result["errors"])


def test_receipt_transaction_id_mismatch_fails(tmp_path: Path):
    paths = _write_bound_files(tmp_path)
    result = _validate(paths, expected_transaction_id="tx-other")
    assert result["validation_passed"] is False
    assert result["transaction_id_matches"] is False


def test_receipt_source_commit_mismatch_fails(tmp_path: Path):
    paths = _write_bound_files(tmp_path)
    result = _validate(paths, expected_source_commit_sha="deadbeef")
    assert result["validation_passed"] is False
    assert result["source_commit_matches"] is False


def test_receipt_non_passed_completion_fails(tmp_path: Path):
    paths = _write_bound_files(tmp_path)
    receipt = json.loads(paths["receipt"].read_text(encoding="utf-8"))
    receipt["freeze_completion_status"] = "failed"
    paths["receipt"].write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    result = _validate(paths)
    assert result["validation_passed"] is False
    assert any("freeze_completion_status must be passed" in err for err in result["errors"])


def test_receipt_publish_status_not_committed_fails(tmp_path: Path):
    paths = _write_bound_files(tmp_path)
    publish = json.loads(paths["publish"].read_text(encoding="utf-8"))
    publish["publish_status"] = "rolled_back"
    publish["publish_completed"] = False
    paths["publish"].write_text(json.dumps(publish, indent=2) + "\n", encoding="utf-8")
    result = _validate(paths)
    assert result["validation_passed"] is False
    assert any("publish_status" in err for err in result["errors"])


def test_receipt_freeze_run_exit_code_nonzero_fails(tmp_path: Path):
    paths = _write_bound_files(tmp_path)
    freeze = json.loads(paths["freeze"].read_text(encoding="utf-8"))
    freeze["exit_code"] = 4
    paths["freeze"].write_text(json.dumps(freeze, indent=2) + "\n", encoding="utf-8")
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
    result = _validate(paths)
    assert result["validation_passed"] is False
    assert any("exit_code=0" in err for err in result["errors"])


def test_receipt_consistency_report_failed_fails(tmp_path: Path):
    paths = _write_bound_files(tmp_path)
    consistency = {"freeze_status_consistency_passed": False, "errors": ["forced failure"]}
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
    result = _validate(paths)
    assert result["validation_passed"] is False
    assert any("consistency report validation failed" in err for err in result["errors"])


def test_receipt_generation_requires_bound_files_on_disk(tmp_path: Path):
    paper = tmp_path / "paper_artifact_manifest.json"
    publish = tmp_path / "publish_status.json"
    freeze = tmp_path / "freeze_run_status.json"
    consistency = tmp_path / "freeze_status_consistency_validator.json"
    receipt = tmp_path / "freeze_completion_receipt.json"
    paper.write_text(json.dumps(_paper_manifest()), encoding="utf-8")
    publish.write_text(json.dumps(_publish_status()), encoding="utf-8")
    freeze.write_text(json.dumps(_freeze_run_status()), encoding="utf-8")
    with pytest.raises(FreezeReceiptWriteError):
        write_freeze_completion_receipt(
            receipt,
            transaction_id="tx1",
            artifact_manifest_path=paper,
            publish_status_path=publish,
            freeze_run_status_path=freeze,
            consistency_path=consistency,
            freeze_status_consistency_passed=True,
            freeze_completion_status="passed",
            source_commit_sha="abc1234",
            repo_root=tmp_path / "repo",
            run_root=tmp_path / "run",
        )


def test_receipt_sha_from_disk_bytes_not_reserialized_json(tmp_path: Path):
    paths = _write_bound_files(tmp_path)
    receipt_before = json.loads(paths["receipt"].read_text(encoding="utf-8"))
    publish = json.loads(paths["publish"].read_text(encoding="utf-8"))
    paths["publish"].write_text(json.dumps(publish, indent=4) + "\n", encoding="utf-8")
    reserialized_sha = sha256_file(paths["publish"])
    assert reserialized_sha != receipt_before["publish_status_sha256"]
    result = _validate(paths)
    assert result["validation_passed"] is False
    assert result["publish_status_sha_matches"] is False


def test_post_receipt_state_modification_invalidates_receipt(tmp_path: Path):
    paths = _write_bound_files(tmp_path)
    assert _validate(paths)["validation_passed"]
    paths["freeze"].write_text(paths["freeze"].read_text(encoding="utf-8") + " ", encoding="utf-8")
    assert not _validate(paths)["validation_passed"]


def test_regenerated_receipt_passes_after_state_file_change(tmp_path: Path):
    paths = _write_bound_files(tmp_path)
    paths["freeze"].write_text(paths["freeze"].read_text(encoding="utf-8") + " ", encoding="utf-8")
    assert not _validate(paths)["validation_passed"]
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
    assert _validate(paths)["validation_passed"]


def test_finalize_writes_receipt_with_sha_and_validates(tmp_path: Path):
    paper = tmp_path / "paper_artifact_manifest.json"
    paper.write_text(json.dumps(_paper_manifest()), encoding="utf-8")
    run_root = tmp_path / "run"
    run_root.mkdir()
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
    assert exit_code == 0
    receipt_path = run_root / "freeze_completion_receipt.json"
    assert receipt_path.is_file()
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    for key in (
        "artifact_manifest_sha256",
        "publish_status_sha256",
        "freeze_run_status_sha256",
        "consistency_report_sha256",
    ):
        assert key in receipt
        assert len(receipt[key]) == 64
    assert consistency["receipt_validation"]["validation_passed"] is True


def test_finalize_receipt_validation_failure_returns_nonzero(tmp_path: Path, monkeypatch):
    paper = tmp_path / "paper_artifact_manifest.json"
    paper.write_text(json.dumps(_paper_manifest()), encoding="utf-8")
    run_root = tmp_path / "run"
    run_root.mkdir()

    def _fail_validation(**kwargs):
        return {
            "validation_passed": False,
            "receipt_present": True,
            "receipt_valid_json": True,
            "transaction_id_matches": True,
            "source_commit_matches": True,
            "artifact_manifest_sha_matches": False,
            "publish_status_sha_matches": True,
            "freeze_run_status_sha_matches": True,
            "consistency_report_sha_matches": True,
            "errors": ["freeze completion receipt validation failed"],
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
    freeze_payload = json.loads((run_root / "freeze_run_status.json").read_text(encoding="utf-8"))
    assert freeze_payload["freeze_status"] == "failed_receipt_validation"
    assert freeze_payload["freeze_completion_status"] == "failed_receipt_validation"
    assert consistency["receipt_validation"]["validation_passed"] is False


def _rewrite_receipt(paths: dict[str, Path], mutate) -> None:
    receipt = json.loads(paths["receipt"].read_text(encoding="utf-8"))
    mutate(receipt)
    paths["receipt"].write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")


def _rewrite_paper(paths: dict[str, Path], mutate) -> None:
    paper = json.loads(paths["paper"].read_text(encoding="utf-8"))
    mutate(paper)
    paths["paper"].write_text(json.dumps(paper, indent=2) + "\n", encoding="utf-8")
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


@pytest.mark.parametrize(
    ("mutate_paper", "expected_error"),
    [
        (lambda p: p.pop("publish_transaction_id", None), "publish_transaction_id missing"),
        (lambda p: p.update({"publish_transaction_id": "tx1", "transaction_id": None}), None),
        (lambda p: p.update({"publish_transaction_id": None, "transaction_id": "tx1"}), "publish_transaction_id missing"),
        (lambda p: p.update({"publish_transaction_id": "", "transaction_id": "tx1"}), "publish_transaction_id missing"),
        (lambda p: p.update({"publish_transaction_id": "   ", "transaction_id": "tx1"}), "publish_transaction_id missing"),
        (lambda p: p.update({"publish_transaction_id": 123, "transaction_id": "tx1"}), "publish_transaction_id missing"),
        (lambda p: p.update({"publish_transaction_id": "tx2", "transaction_id": "tx1"}), "transaction_id fields disagree"),
        (lambda p: p.update({"publish_transaction_id": "tx2", "transaction_id": "tx2"}), "transaction_id mismatch"),
    ],
)
def test_manifest_publish_transaction_id_rules(
    tmp_path: Path, mutate_paper, expected_error: str | None
):
    paths = _write_bound_files(tmp_path)
    _rewrite_paper(paths, mutate_paper)
    result = _validate(paths)
    if expected_error is None:
        assert result["validation_passed"] is True
    else:
        assert result["validation_passed"] is False
        assert any(expected_error in err for err in result["errors"])


def test_manifest_only_transaction_id_fails_without_publish_tx(tmp_path: Path):
    paths = _write_bound_files(tmp_path)
    paper = json.loads(paths["paper"].read_text(encoding="utf-8"))
    del paper["publish_transaction_id"]
    paths["paper"].write_text(json.dumps(paper, indent=2) + "\n", encoding="utf-8")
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
    result = _validate(paths)
    assert result["validation_passed"] is False
    assert any("publish_transaction_id missing" in err for err in result["errors"])


@pytest.mark.parametrize(
    ("field", "bound_key", "path_key", "bad_value", "expected_fragment"),
    [
        ("flat path", "publish_status", "publish_status_path", "", "flat path must be a non-empty string"),
        ("bound path", "publish_status", "publish_status_path", "", "bound path must be a non-empty string"),
        ("flat path", "publish_status", "publish_status_path", "   ", "flat path must be a non-empty string"),
        ("flat path", "publish_status", "publish_status_path", 123, "flat path must be a string"),
        ("bound path", "publish_status", "publish_status_path", True, "bound path must be a string"),
        ("flat path", "publish_status", "publish_status_path", [], "flat path must be a string"),
        ("bound path", "publish_status", "publish_status_path", {}, "bound path must be a string"),
    ],
)
def test_binding_path_schema_strict(
    tmp_path: Path,
    field: str,
    bound_key: str,
    path_key: str,
    bad_value,
    expected_fragment: str,
):
    paths = _write_bound_files(tmp_path)

    def mutate(receipt: dict) -> None:
        if field.startswith("flat"):
            receipt[path_key] = bad_value
        else:
            receipt["bound_artifacts"][bound_key]["path"] = bad_value

    _rewrite_receipt(paths, mutate)
    result = _validate(paths)
    assert result["binding_schema_valid"] is False
    assert result["schema_valid"] is False
    assert result["validation_passed"] is False
    assert any(expected_fragment in err for err in result["errors"])


@pytest.mark.parametrize(
    ("field", "bound_key", "sha_key", "bad_value", "expected_fragment"),
    [
        ("flat sha", "publish_status", "publish_status_sha256", "", "flat sha256 must be a non-empty string"),
        ("bound sha", "publish_status", "publish_status_sha256", "", "bound sha256 must be a non-empty string"),
        ("flat sha", "publish_status", "publish_status_sha256", "   ", "flat sha256 must be a non-empty string"),
        ("flat sha", "publish_status", "publish_status_sha256", 123, "flat sha256 must be a string"),
        ("bound sha", "publish_status", "publish_status_sha256", False, "bound sha256 must be a string"),
        ("flat sha", "publish_status", "publish_status_sha256", "abc", "invalid sha256 format"),
        ("flat sha", "publish_status", "publish_status_sha256", "g" * 64, "invalid sha256 format"),
        ("flat sha", "publish_status", "publish_status_sha256", "A" * 64, "lowercase hexadecimal"),
    ],
)
def test_binding_sha_schema_strict(
    tmp_path: Path,
    field: str,
    bound_key: str,
    sha_key: str,
    bad_value,
    expected_fragment: str,
):
    paths = _write_bound_files(tmp_path)

    def mutate(receipt: dict) -> None:
        if field.startswith("flat"):
            receipt[sha_key] = bad_value
        else:
            receipt["bound_artifacts"][bound_key]["sha256"] = bad_value

    _rewrite_receipt(paths, mutate)
    result = _validate(paths)
    assert result["binding_schema_valid"] is False
    assert result["schema_valid"] is False
    assert result["validation_passed"] is False
    assert any(expected_fragment in err for err in result["errors"])


def test_binding_path_disagreement_fails_schema(tmp_path: Path):
    paths = _write_bound_files(tmp_path)

    def mutate(receipt: dict) -> None:
        receipt["publish_status_path"] = "publish_status.json"
        receipt["bound_artifacts"]["publish_status"]["path"] = "other_publish_status.json"

    _rewrite_receipt(paths, mutate)
    result = _validate(paths)
    assert result["binding_schema_valid"] is False
    assert result["schema_valid"] is False
    assert any("path fields disagree" in err for err in result["errors"])


def test_binding_sha_disagreement_fails_schema(tmp_path: Path):
    paths = _write_bound_files(tmp_path)
    receipt = json.loads(paths["receipt"].read_text(encoding="utf-8"))
    good_sha = receipt["publish_status_sha256"]
    bad_sha = "0" * 64 if good_sha != "0" * 64 else "1" * 64
    receipt["publish_status_sha256"] = good_sha
    receipt["bound_artifacts"]["publish_status"]["sha256"] = bad_sha
    paths["receipt"].write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    result = _validate(paths)
    assert result["binding_schema_valid"] is False
    assert any("sha256 fields disagree" in err for err in result["errors"])


def test_missing_publish_status_transaction_id_fails(tmp_path: Path):
    paths = _write_bound_files(tmp_path)
    publish = json.loads(paths["publish"].read_text(encoding="utf-8"))
    del publish["transaction_id"]
    paths["publish"].write_text(json.dumps(publish, indent=2) + "\n", encoding="utf-8")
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
    result = _validate(paths)
    assert result["validation_passed"] is False
    assert any("publish_status transaction_id missing" in err for err in result["errors"])


def test_missing_freeze_run_status_transaction_id_fails(tmp_path: Path):
    paths = _write_bound_files(tmp_path)
    freeze = json.loads(paths["freeze"].read_text(encoding="utf-8"))
    del freeze["transaction_id"]
    paths["freeze"].write_text(json.dumps(freeze, indent=2) + "\n", encoding="utf-8")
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
    result = _validate(paths)
    assert result["validation_passed"] is False
    assert any("freeze_run_status transaction_id missing" in err for err in result["errors"])


def _write_validation_report(paths: dict[str, Path], validation: dict) -> Path:
    from fire_agent_demo.control_planes.evaluation.freeze.freeze_status_consistency_validator import (
        build_receipt_validation_report_payload,
        write_freeze_completion_receipt_validation_report,
    )

    report_path = paths["run_root"] / "freeze_completion_receipt_validation.json"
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
    write_freeze_completion_receipt_validation_report(report_path, payload)
    return report_path


def test_evidence_bundle_valid_on_success(tmp_path: Path):
    from fire_agent_demo.control_planes.evaluation.freeze.freeze_status_consistency_validator import (
        validate_freeze_receipt_evidence_bundle,
    )

    paths = _write_bound_files(tmp_path)
    validation = _validate(paths, expected_transaction_id="tx1", expected_source_commit_sha="abc1234")
    _write_validation_report(paths, validation)
    bundle = validate_freeze_receipt_evidence_bundle(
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
    )
    assert bundle["evidence_bundle_valid"] is True
    assert bundle["receipt_sha_matches"] is True
    assert bundle["revalidation_matches_report"] is True


def test_evidence_bundle_fails_when_receipt_tampered(tmp_path: Path):
    from fire_agent_demo.control_planes.evaluation.freeze.freeze_status_consistency_validator import (
        validate_freeze_receipt_evidence_bundle,
    )

    paths = _write_bound_files(tmp_path)
    validation = _validate(paths)
    _write_validation_report(paths, validation)
    data = paths["receipt"].read_bytes()
    paths["receipt"].write_bytes(data + b" ")
    bundle = validate_freeze_receipt_evidence_bundle(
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
    )
    assert bundle["evidence_bundle_valid"] is False
    assert any("sha binding mismatch" in err for err in bundle["errors"])


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("source_commit_sha", 123),
        ("source_commit_sha", True),
        ("source_commit_sha", ""),
        ("generated_at", 123),
        ("generated_at", "not-a-date"),
    ],
)
def test_receipt_header_type_strict(tmp_path: Path, field: str, value):
    paths = _write_bound_files(tmp_path)
    receipt = json.loads(paths["receipt"].read_text(encoding="utf-8"))
    receipt[field] = value
    paths["receipt"].write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    result = _validate(paths)
    assert result["header_schema_valid"] is False
    assert result["schema_valid"] is False
    assert result["validation_passed"] is False


def test_receipt_created_at_missing_fails_header_schema(tmp_path: Path):
    paths = _write_bound_files(tmp_path)
    receipt = json.loads(paths["receipt"].read_text(encoding="utf-8"))
    del receipt["created_at"]
    paths["receipt"].write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    result = _validate(paths)
    assert result["header_schema_valid"] is False
    assert any("created_at" in err for err in result["errors"])


def test_receipt_created_at_mismatch_fails_header_schema(tmp_path: Path):
    paths = _write_bound_files(tmp_path)
    receipt = json.loads(paths["receipt"].read_text(encoding="utf-8"))
    receipt["created_at"] = "2000-01-01T00:00:00+00:00"
    paths["receipt"].write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    result = _validate(paths)
    assert result["header_schema_valid"] is False
    assert any("created_at must match generated_at" in err for err in result["errors"])


def test_failure_diagnostic_bundle_not_valid_even_when_flags_match(tmp_path: Path):
    from fire_agent_demo.control_planes.evaluation.freeze.freeze_status_consistency_validator import (
        build_receipt_validation_report_payload,
        validate_freeze_receipt_evidence_bundle,
        write_freeze_completion_receipt_validation_report,
    )

    paths = _write_bound_files(tmp_path)
    receipt = json.loads(paths["receipt"].read_text(encoding="utf-8"))
    del receipt["generated_at"]
    paths["receipt"].write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    failed_validation = _validate(paths)
    assert failed_validation["validation_passed"] is False
    report_path = paths["run_root"] / "freeze_completion_receipt_validation.json"
    payload = build_receipt_validation_report_payload(
        {
            **failed_validation,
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
    write_freeze_completion_receipt_validation_report(report_path, payload)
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
    assert bundle["revalidation_matches_report"] is True
    assert any("revalidation failed" in err for err in bundle["errors"])
    assert any(
        "does not certify a successful receipt" in err for err in bundle["errors"]
    )
