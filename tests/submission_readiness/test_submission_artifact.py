from __future__ import annotations

import hashlib
import json
from pathlib import Path

from scripts.submission.validate_artifact_checksums import (
    checksum_candidates,
    validate as validate_checksums,
)
from scripts.submission.validate_repository_safety import validate as validate_safety


ROOT = Path(__file__).resolve().parents[2]
RUN = (
    ROOT
    / "research_artifacts"
    / "submission_preparation_v1"
    / "runs"
    / "pre-submission-phase-a-20260722"
)
UBUNTU_RUN = RUN.parent / "pre-submission-phase-a-20260722-ubuntu-verified"
REQUIRED_FILES = {
    "run_manifest.json",
    "environment.json",
    "git_state_before.json",
    "git_state_after.json",
    "claim_inventory.json",
    "claim_status_summary.json",
    "claim_evidence_matrix.csv",
    "expert_freeze_manifest.json",
    "expert_sampling_report.json",
    "expert_package_validation.json",
    "leakage_report.json",
    "privacy_report.json",
    "test_summary.json",
    "ci_plan.json",
    "develop_comparison.json",
    "develop_merge_simulation.json",
    "git_tracking_audit.json",
    "checksums.json",
}


def load(name: str) -> dict[str, object]:
    return json.loads((RUN / name).read_text(encoding="utf-8"))


def test_submission_artifact_has_frozen_inventory_and_flags() -> None:
    assert {path.name for path in RUN.iterdir() if path.is_file()} == REQUIRED_FILES
    manifest = load("run_manifest.json")
    assert manifest["PAPER_DRAFT_READY"] is True
    assert manifest["EXPERT_PACKAGE_FROZEN"] is True
    assert manifest["METHOD_IMPLEMENTATION_READY"] is True
    assert manifest["DEVELOP_PR_READY"] is True
    assert manifest["MAIN_RELEASE_READY"] is False
    assert manifest["annotation_execution_status"] == "PENDING_HUMAN"
    assert manifest["formal_result"] is False
    assert manifest["paid_api_calls"] == 0
    assert manifest["deepeval_calls"] == 0
    assert manifest["remote_embedding_calls"] == 0


def test_submission_artifact_checksums_are_valid() -> None:
    result = validate_checksums(ROOT, require_submission=True)
    assert result["status"] == "PASS", result["errors"]
    assert result["submission_checksum_status"] == "PASS"
    assert result["submission_runs_checked"] == 2


def test_checksum_portability_allows_only_line_ending_changes(tmp_path: Path) -> None:
    artifact = tmp_path / "artifact.json"
    artifact.write_bytes(b'{"status": "PASS"}\n')
    crlf_hash = hashlib.sha256(b'{"status": "PASS"}\r\n').hexdigest()
    assert crlf_hash in checksum_candidates(artifact)

    artifact.write_bytes(b'{"status": "FAIL"}\n')
    assert crlf_hash not in checksum_candidates(artifact)


def test_ubuntu_verified_run_records_timeout_without_downgrading_readiness() -> None:
    manifest = json.loads((UBUNTU_RUN / "run_manifest.json").read_text(encoding="utf-8"))
    summary = json.loads((UBUNTU_RUN / "test_summary.json").read_text(encoding="utf-8"))
    assert manifest["DEVELOP_PR_READY"] is True
    assert manifest["METHOD_IMPLEMENTATION_READY"] is True
    assert manifest["MAIN_RELEASE_READY"] is False
    assert summary["full_regression"]["status"] == "TIMEOUT"
    assert summary["control_full_regression"]["status"] == "PASS"
    assert summary["focused_tests"]["status"] == "PASS"


def test_phase_a_paths_have_no_security_or_portability_findings() -> None:
    result = validate_safety(ROOT, allow_pending_final=True)
    assert result["secret_findings"] == 0
    assert result["privacy_findings"] == 0
    assert result["absolute_path_findings"] == 0
    assert result["oversized_files"] == 0
    assert result["ignored_files"] == 0
    assert result["git_add_dry_run_success"] is True
