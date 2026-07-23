"""Audit Phase A paths for tracking, secrets, private data, absolute paths, and size."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
from typing import Any, Iterable
import zipfile


TEXT_SUFFIXES = {".md", ".json", ".jsonl", ".csv", ".py", ".mjs", ".yml", ".yaml", ".toml"}
SECRET_PATTERNS = {
    "api_key": re.compile(r"\b(?:sk|api)[-_][A-Za-z0-9_-]{16,}\b"),
    "authorization": re.compile(r"Authorization\s*:\s*[^\s<]{12,}", re.IGNORECASE),
    "bearer": re.compile(r"Bearer\s+[A-Za-z0-9._-]{12,}", re.IGNORECASE),
    "password_value": re.compile(r"password\s*[:=]\s*['\"]?[^\s<'\"]{8,}", re.IGNORECASE),
}
ABSOLUTE_PATTERNS = {
    "windows_drive": re.compile(r"\b[A-Za-z]:\\"),
    "windows_user": re.compile(r"C:\\Users\\", re.IGNORECASE),
    "unix_user": re.compile(r"/(?:Users|home)/[^/\s]+/"),
}
EMAIL_PATTERN = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)


def run_git(repo_root: Path, arguments: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *arguments],
        cwd=repo_root,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )


def iter_files(roots: Iterable[Path]) -> Iterable[Path]:
    for root in roots:
        if root.is_file():
            yield root
        elif root.is_dir():
            yield from (
                item
                for item in root.rglob("*")
                if item.is_file()
                and "__pycache__" not in item.parts
                and item.suffix.lower() not in {".pyc", ".pyo"}
            )


def text_content(path: Path) -> str:
    if path.suffix.lower() == ".xlsx":
        with zipfile.ZipFile(path) as archive:
            return "\n".join(
                archive.read(name).decode("utf-8", errors="ignore")
                for name in archive.namelist()
                if name.endswith(".xml")
            )
    if path.suffix.lower() in TEXT_SUFFIXES:
        return path.read_text(encoding="utf-8", errors="ignore")
    return ""


def validate(repo_root: Path, allow_pending_final: bool = False) -> dict[str, Any]:
    roots = [
        repo_root / "docs" / "paper" / "fse_seams_v1",
        repo_root / "expert_validation" / "v1",
        repo_root / "research_artifacts" / "submission_preparation_v1",
        repo_root
        / "research_artifacts"
        / "deepeval_system_comparison_v1"
        / "releases"
        / "real-v1-20260722T043500Z-formal-v1",
        repo_root
        / "research_artifacts"
        / "merge_readiness_v1"
        / "runs"
        / "formal-merge-readiness-20260723-v1",
        repo_root / "docs" / "audits" / "develop_integration_v1",
        repo_root / ".github" / "workflows" / "a-cham-submission-readiness.yml",
    ]
    required = roots[:2] if allow_pending_final else roots
    errors = [f"missing required path: {path.relative_to(repo_root)}" for path in required if not path.exists()]
    files = list(iter_files(path for path in roots if path.exists()))
    findings: list[dict[str, str]] = []
    for path in files:
        relative = path.relative_to(repo_root).as_posix()
        if path.stat().st_size > 5 * 1024 * 1024:
            findings.append({"type": "oversized", "path": relative})
        text = text_content(path)
        for name, pattern in SECRET_PATTERNS.items():
            if pattern.search(text):
                findings.append({"type": f"secret:{name}", "path": relative})
        for name, pattern in ABSOLUTE_PATTERNS.items():
            if pattern.search(text):
                findings.append({"type": f"absolute:{name}", "path": relative})
        if EMAIL_PATTERN.search(text):
            findings.append({"type": "privacy:email", "path": relative})
    ignored = []
    untracked = []
    for path in files:
        relative = path.relative_to(repo_root).as_posix()
        if run_git(repo_root, ["check-ignore", "--quiet", "--", relative]).returncode == 0:
            ignored.append(relative)
        if run_git(repo_root, ["ls-files", "--error-unmatch", "--", relative]).returncode != 0:
            untracked.append(relative)
    dry_run = run_git(
        repo_root,
        ["add", "--dry-run", "--", *[str(path.relative_to(repo_root)) for path in required if path.exists()]],
    )
    if dry_run.returncode != 0:
        errors.append(f"git add dry-run failed: {dry_run.stderr.strip()}")
    errors.extend(f"ignored file: {item}" for item in ignored)
    if not allow_pending_final:
        errors.extend(f"untracked file: {item}" for item in untracked)
    errors.extend(f"{item['type']}: {item['path']}" for item in findings)
    return {
        "status": "PASS" if not errors else "FAIL",
        "scanned_files": len(files),
        "ignored_files": len(ignored),
        "untracked_files": len(untracked),
        "secret_findings": sum(item["type"].startswith("secret:") for item in findings),
        "privacy_findings": sum(item["type"].startswith("privacy:") for item in findings),
        "absolute_path_findings": sum(item["type"].startswith("absolute:") for item in findings),
        "oversized_files": sum(item["type"] == "oversized" for item in findings),
        "git_add_dry_run_success": dry_run.returncode == 0,
        "errors": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path)
    parser.add_argument("--allow-pending-final-artifacts", action="store_true")
    args = parser.parse_args()
    root = args.repo_root or Path(__file__).resolve().parents[2]
    result = validate(root.resolve(), allow_pending_final=args.allow_pending_final_artifacts)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
