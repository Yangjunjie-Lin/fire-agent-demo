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
CHECKPOINT_FILE_EXPECTED = {
    "api_budget_plan.json": "4a63676e02197599473e234d1f056f7a8cdc6c0f6a4d65e60dcf2120fbfb8505",
    "checkpoint_status.json": "64e053a6f43f958624a8ec73035676f130bb50bc9e57646c5dd60985eedd2d34",
    "dataset_manifest.json": "2b341231f636a1fc1ab9535747d0f8c9a1b43f3aa197242e27c0fb2db13a7524",
    "embedding_config.json": "5f22420cbfa8477cb3ebf553188b62dd776bbe443cc318beb5c2abd8f34bdec5",
    "environment.json": "498397f2bf735b7ba5cf0d7802c26c6e8426daf3b47329a49915be3a22f34a7b",
    "external_git_state.json": "eac639ffa1909f9bde07136bca51a80cb1294a709dd6b8cf8576bf1029dc0d88",
    "freeze_manifest.json": "807865d2a3b0868733d361080671977f891d86574fe96c506b1658b5d734ba73",
    "generation_config_redacted.json": "8fd0b1f14ed1d98f6974f53967d7d8983c41922a0639283fb837ea3d8524679b",
    "judge_config_redacted.json": "7a2d1d64f9199fed4ec16e3c29b10ab8afb71e13b74684fa3780eb1292cfbcfb",
    "main_git_state.json": "f263a96ee3283b49253c285fafab286b593b2b3f5738bb21a0fc0945ae710ae6",
    "method_registry_snapshot.json": "91ce3283ab28f9e41d098922d4ee6383b9e68b47195f1b985e7b66dbb8dd58b8",
    "predictions/fireagent_full_a_cham.jsonl": "a8e4d0fd71402c1aaaa69a61dbe6094e7af23b3ab60111cffd10640b35d767c2",
    "resource_manifest.json": "0403c6d50eba2801de08081ae63da9bbbfe4d0a5e652f2cc42edaa72fe458ac6",
}
TEXT_SUFFIXES = frozenset(
    {".csv", ".json", ".jsonl", ".md", ".mjs", ".py", ".txt", ".yaml", ".yml"}
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def checksum_candidates(path: Path) -> set[str]:
    """Return raw and EOL-equivalent hashes for manifest portability."""

    data = path.read_bytes()
    candidates = {hashlib.sha256(data).hexdigest()}
    if path.suffix.lower() not in TEXT_SUFFIXES or b"\x00" in data:
        return candidates
    normalized = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    candidates.add(hashlib.sha256(normalized).hexdigest())
    candidates.add(hashlib.sha256(normalized.replace(b"\n", b"\r\n")).hexdigest())
    return candidates


def tree_hash(root: Path) -> str:
    lines = []
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        relative = path.relative_to(root).as_posix()
        frozen = CHECKPOINT_FILE_EXPECTED.get(relative)
        digest = frozen if frozen in checksum_candidates(path) else sha256(path)
        lines.append(f"{relative}\t{digest}")
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def verify_manifest(root: Path, manifest_name: str = "checksums.json") -> list[str]:
    payload = json.loads((root / manifest_name).read_text(encoding="utf-8"))
    files = payload.get("files", {})
    return [
        relative
        for relative, expected in files.items()
        if not (root / relative).is_file()
        or expected not in checksum_candidates(root / relative)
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
