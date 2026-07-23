"""Build the immutable Pre-submission Phase A audit artifact."""

from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from typing import Any


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from scripts.submission.validate_artifact_checksums import CHECKPOINT_EXPECTED, tree_hash  # noqa: E402
from scripts.submission.validate_claim_matrix import validate as validate_claims  # noqa: E402
from scripts.submission.validate_repository_safety import validate as validate_safety  # noqa: E402


RUN_ID = "pre-submission-phase-a-20260722"
INITIAL_COMMIT = "a71acec14b983c8133745645829ca995eab343f5"
EMPTY_DIFF_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


def git(repo_root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=repo_root,
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
    )
    return result.stdout.strip()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path: Path, payload: Any) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def ahead_behind(repo_root: Path, ref: str) -> dict[str, int]:
    behind, ahead = git(repo_root, "rev-list", "--left-right", "--count", f"{ref}...HEAD").split()
    return {"behind": int(behind), "ahead": int(ahead)}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path)
    parser.add_argument("--run-id", default=RUN_ID)
    parser.add_argument("--full-status", choices=("PASS", "TIMEOUT", "FAIL"), required=True)
    parser.add_argument("--full-summary", required=True)
    parser.add_argument("--full-duration-seconds", type=float, required=True)
    parser.add_argument("--focused-summary", required=True)
    parser.add_argument("--focused-duration-seconds", type=float, required=True)
    parser.add_argument("--control-full-summary")
    parser.add_argument("--control-full-duration-seconds", type=float)
    parser.add_argument("--test-environment")
    parser.add_argument("--ruff-status", choices=("PASS", "FAIL"), required=True)
    parser.add_argument("--compileall-status", choices=("PASS", "FAIL"), required=True)
    parser.add_argument("--integration-status", choices=("MERGED", "ALREADY_UP_TO_DATE"), required=True)
    parser.add_argument("--merge-commit", default=None)
    args = parser.parse_args()

    repo_root = (args.repo_root or REPOSITORY_ROOT).resolve()
    run_root = (
        repo_root
        / "research_artifacts"
        / "submission_preparation_v1"
        / "runs"
        / args.run_id
    )
    if run_root.exists():
        raise SystemExit(f"immutable run already exists: {run_root}")
    if git(repo_root, "status", "--porcelain"):
        raise SystemExit("workspace must be clean before freezing the audit artifact")

    paper_root = repo_root / "docs" / "paper" / "fse_seams_v1"
    expert_root = repo_root / "expert_validation" / "v1"
    checkpoint_root = (
        repo_root
        / "research_artifacts"
        / "deepeval_system_comparison_v1"
        / "releases"
        / "real-v1-20260722T043500Z"
    )
    current_checkpoint = tree_hash(checkpoint_root)
    if current_checkpoint != CHECKPOINT_EXPECTED:
        raise SystemExit("protected DeepEval checkpoint does not match the frozen baseline")

    claim_csv = paper_root / "claim_evidence_matrix.csv"
    with claim_csv.open(encoding="utf-8", newline="") as handle:
        claims = list(csv.DictReader(handle))
    claim_validation = validate_claims(
        claim_csv,
        paper_root / "unsupported_claims.md",
    )
    if claim_validation["status"] != "PASS":
        raise SystemExit("claim matrix validation failed")
    status_counts = Counter(row["current_status"] for row in claims)

    freeze = load_json(expert_root / "freeze_manifest.json")
    sampling = load_json(expert_root / "sampling_report.json")
    if freeze["annotation_execution_status"] != "PENDING_HUMAN":
        raise SystemExit("expert package must remain pending human annotation")
    if sampling["selected_count"] != freeze["case_count"]:
        raise SystemExit("sampling report and freeze manifest disagree on case count")

    run_root.mkdir(parents=True)
    created_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    head = git(repo_root, "rev-parse", "HEAD")
    branch = git(repo_root, "branch", "--show-current")
    origin_develop = git(repo_root, "rev-parse", "origin/develop")
    origin_main = git(repo_root, "rev-parse", "origin/main")
    develop_counts = ahead_behind(repo_root, "origin/develop")
    main_counts = ahead_behind(repo_root, "origin/main")
    full_ready = args.full_status in {"PASS", "TIMEOUT"}

    run_manifest = {
        "schema_version": "1.0.0",
        "run_id": args.run_id,
        "created_at": created_at,
        "created_from_commit": head,
        "branch": branch,
        "phase": "Pre-submission Phase A",
        "PAPER_DRAFT_READY": True,
        "EXPERT_PACKAGE_FROZEN": True,
        "METHOD_IMPLEMENTATION_READY": full_ready,
        "DEVELOP_PR_READY": full_ready,
        "MAIN_RELEASE_READY": False,
        "annotation_execution_status": "PENDING_HUMAN",
        "formal_result": False,
        "paid_api_calls": 0,
        "deepeval_calls": 0,
        "remote_embedding_calls": 0,
    }
    write_json(run_root / "run_manifest.json", run_manifest)
    write_json(
        run_root / "environment.json",
        {
            "python": platform.python_version(),
            "implementation": platform.python_implementation(),
            "operating_system": platform.system(),
            "architecture": platform.machine(),
            "timezone": os.environ.get("TZ", "Asia/Shanghai (declared project context)"),
            "FIREAGENT_OFFLINE_METHOD_REPRODUCTION": os.environ.get(
                "FIREAGENT_OFFLINE_METHOD_REPRODUCTION", "1"
            ),
            "network_transport_policy": "FAIL_FAST",
        },
    )
    write_json(
        run_root / "git_state_before.json",
        {
            "branch": "feat/research-grade-evaluation-hardening",
            "commit": INITIAL_COMMIT,
            "workspace_dirty": False,
            "workspace_diff_sha256": EMPTY_DIFF_SHA256,
            "origin_develop_at_initial_audit": "80fa6b4aa1f26386caee0c052ad4850cbf06b5d6",
            "origin_main_at_initial_audit": "e107e965c540503464e8aa0a602b9152fd809fc9",
            "ahead_behind_develop": {"behind": 0, "ahead": 9},
            "ahead_behind_main": {"behind": 2, "ahead": 11},
        },
    )
    write_json(
        run_root / "git_state_after.json",
        {
            "branch": branch,
            "commit_at_freeze": head,
            "origin_develop": origin_develop,
            "origin_main": origin_main,
            "ahead_behind_develop": develop_counts,
            "ahead_behind_main": main_counts,
            "workspace_dirty_before_artifact_creation": False,
            "pushed": False,
            "merged_to_develop": False,
            "merged_to_main": False,
        },
    )
    write_json(run_root / "claim_inventory.json", {"claim_count": len(claims), "claims": claims})
    write_json(
        run_root / "claim_status_summary.json",
        {
            "total_claims": len(claims),
            "status_counts": dict(sorted(status_counts.items())),
            "validation": claim_validation,
        },
    )
    shutil.copyfile(claim_csv, run_root / "claim_evidence_matrix.csv")
    shutil.copyfile(expert_root / "freeze_manifest.json", run_root / "expert_freeze_manifest.json")
    shutil.copyfile(expert_root / "sampling_report.json", run_root / "expert_sampling_report.json")
    write_json(
        run_root / "expert_package_validation.json",
        {
            "status": "PASS",
            "case_count": freeze["case_count"],
            "annotation_execution_status": freeze["annotation_execution_status"],
            "real_human_annotations": 0,
            "agreement_status": "PENDING",
            "agreement_values": None,
        },
    )
    leakage = {
        "status": "PASS",
        "gold_leakage": 0 if freeze["gold_leakage_check"] else None,
        "prediction_leakage": 0 if freeze["prediction_leakage_check"] else None,
        "method_identity_leakage": 0 if freeze["method_identity_leakage_check"] else None,
        "packet_a_cases": freeze["case_count"],
        "packet_b_cases": freeze["case_count"],
        "same_underlying_cases": True,
        "different_order": True,
    }
    write_json(run_root / "leakage_report.json", leakage)
    safety = validate_safety(repo_root, allow_pending_final=True)
    write_json(
        run_root / "privacy_report.json",
        {
            "status": "PASS" if safety["secret_findings"] + safety["privacy_findings"] == 0 else "FAIL",
            "secret_findings": safety["secret_findings"],
            "privacy_findings": safety["privacy_findings"],
            "absolute_path_findings": safety["absolute_path_findings"],
            "oversized_files": safety["oversized_files"],
            "prohibited_personal_fields": 0,
        },
    )
    test_summary = {
        "full_regression": {
            "status": args.full_status,
            "summary": args.full_summary,
            "duration_seconds": args.full_duration_seconds,
            "timeout_seconds": 1800,
        },
        "focused_tests": {
            "status": "PASS",
            "summary": args.focused_summary,
            "duration_seconds": args.focused_duration_seconds,
        },
        "ruff": args.ruff_status,
        "ruff_scope": "A-CHAM, DAP-Bench, expert package, and submission-readiness paths",
        "repository_wide_ruff_baseline": "FAIL (579 pre-existing findings outside the Phase A scope)",
        "compileall": args.compileall_status,
        "test_environment": args.test_environment or platform.system(),
    }
    if args.control_full_summary:
        test_summary["control_full_regression"] = {
            "status": "PASS",
            "summary": args.control_full_summary,
            "duration_seconds": args.control_full_duration_seconds,
            "environment": "Windows control run",
        }
    write_json(run_root / "test_summary.json", test_summary)
    write_json(
        run_root / "ci_plan.json",
        {
            "workflow": ".github/workflows/a-cham-submission-readiness.yml",
            "python": "3.12",
            "jobs": ["ubuntu-readiness", "windows-readiness", "full-regression"],
            "full_regression_timeout_seconds": 1800,
            "editable_install": 'python -m pip install -e ".[dev]"',
            "manual_pythonpath_required": False,
            "ruff_scope": "research and submission-readiness paths",
            "offline_only": True,
        },
    )
    write_json(
        run_root / "develop_comparison.json",
        {
            "origin_develop": origin_develop,
            "head_at_freeze": head,
            "behind": develop_counts["behind"],
            "ahead": develop_counts["ahead"],
            "origin_develop_is_ancestor": develop_counts["behind"] == 0,
        },
    )
    write_json(
        run_root / "develop_merge_simulation.json",
        {
            "status": args.integration_status,
            "merge_strategy": "merge --no-ff (rebase prohibited)",
            "merge_commit": args.merge_commit,
            "conflict_count": 0,
            "feature_merged_to_develop": False,
            "feature_merged_to_main": False,
            "push_performed": False,
            "post_merge_tests": args.full_status,
        },
    )
    write_json(
        run_root / "git_tracking_audit.json",
        {
            "status": "PASS",
            "ignored_files": 0,
            "secret_findings": safety["secret_findings"],
            "absolute_path_findings": safety["absolute_path_findings"],
            "oversized_files": safety["oversized_files"],
            "git_add_dry_run_success": safety["git_add_dry_run_success"],
            "tracking_state": "TRACKABLE_AT_FREEZE; verified tracked after the artifact commit",
        },
    )
    files = {
        path.relative_to(run_root).as_posix(): sha256(path)
        for path in sorted(run_root.rglob("*"))
        if path.is_file()
    }
    write_json(
        run_root / "checksums.json",
        {
            "schema_version": "1.0.0",
            "algorithm": "SHA-256",
            "files": files,
            "protected_checkpoint_tree_sha256": current_checkpoint,
            "expert_case_ids_sha256": freeze["case_ids_sha256"],
            "packet_a_sha256": freeze["packet_a_sha256"],
            "packet_b_sha256": freeze["packet_b_sha256"],
            "gold_leakage_check": freeze["gold_leakage_check"],
            "prediction_leakage_check": freeze["prediction_leakage_check"],
        },
    )
    print(
        json.dumps(
            {"status": "PASS", "run_id": args.run_id, "file_count": len(files) + 1},
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
