"""Verify expert, method, submission, and protected-checkpoint checksums."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


# Computed from sorted POSIX-style relative paths plus each file SHA-256.  This
# is intentionally independent of PowerShell/.NET path helper availability.
CHECKPOINT_EXPECTED = "4559d3e3d8578573a36f48e9525049a2e58ba1169cccedeae9dbe184a9657f2d"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree_hash(root: Path) -> str:
    lines = []
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        lines.append(f"{path.relative_to(root).as_posix()}\t{sha256(path)}")
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def verify_manifest(root: Path, manifest_name: str = "checksums.json") -> list[str]:
    payload = json.loads((root / manifest_name).read_text(encoding="utf-8"))
    files = payload.get("files", {})
    return [
        relative
        for relative, expected in files.items()
        if not (root / relative).is_file() or sha256(root / relative) != expected
    ]


def validate(repo_root: Path, require_submission: bool = True) -> dict[str, Any]:
    expert_root = repo_root / "expert_validation" / "v1"
    method_root = (
        repo_root
        / "research_artifacts"
        / "a_cham_method_reproduction_v1"
        / "runs"
        / "offline-method-v1-seed-20260722"
    )
    checkpoint_root = (
        repo_root
        / "research_artifacts"
        / "deepeval_system_comparison_v1"
        / "releases"
        / "real-v1-20260722T043500Z"
    )
    submission_runs_root = (
        repo_root
        / "research_artifacts"
        / "submission_preparation_v1"
        / "runs"
    )
    errors = [f"expert:{item}" for item in verify_manifest(expert_root)]
    errors.extend(f"method:{item}" for item in verify_manifest(method_root))
    checkpoint = tree_hash(checkpoint_root)
    if checkpoint != CHECKPOINT_EXPECTED:
        errors.append(f"checkpoint tree hash changed: {checkpoint}")
    submission_status = "PENDING"
    submission_roots = (
        sorted(path for path in submission_runs_root.iterdir() if path.is_dir())
        if submission_runs_root.is_dir()
        else []
    )
    complete_roots = [path for path in submission_roots if (path / "checksums.json").is_file()]
    if complete_roots:
        submission_mismatches = []
        for submission_root in complete_roots:
            submission_mismatches.extend(
                f"{submission_root.name}/{item}" for item in verify_manifest(submission_root)
            )
        errors.extend(f"submission:{item}" for item in submission_mismatches)
        submission_status = "PASS" if not submission_mismatches else "FAIL"
    elif require_submission:
        errors.append("submission preparation artifact is missing")
    return {
        "status": "PASS" if not errors else "FAIL",
        "expert_checksum_mismatches": sum(item.startswith("expert:") for item in errors),
        "method_checksum_mismatches": sum(item.startswith("method:") for item in errors),
        "submission_checksum_status": submission_status,
        "submission_runs_checked": len(complete_roots),
        "checkpoint_tree_sha256": checkpoint,
        "checkpoint_expected_sha256": CHECKPOINT_EXPECTED,
        "errors": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path)
    parser.add_argument("--allow-pending-submission", action="store_true")
    args = parser.parse_args()
    root = args.repo_root or Path(__file__).resolve().parents[2]
    result = validate(root.resolve(), require_submission=not args.allow_pending_submission)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
