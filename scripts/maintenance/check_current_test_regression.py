#!/usr/bin/env python3
"""Current feature test regression gate.

Compares pytest --collect-only results between merge-base (origin/develop)
and HEAD using a temporary git worktree for the baseline. This gate must NOT
reuse the historical architecture-migration inventory.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT_ROOT = REPO_ROOT / "outputs" / "test_regression"

CRITICAL_MARKERS = (
    "safety",
    "composer",
    "final_gate",
    "authority",
    "stage_contract",
    "full_pipeline",
    "attack",
    "adversarial",
    "hitl",
    "escp",
)
SECURITY_MARKERS = (
    "security",
    "robustness",
    "attack",
    "adversarial",
    "safety",
    "final_gate",
)


def _run(
    command: list[str],
    *,
    cwd: Path,
    env: dict[str, str] | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=str(cwd),
        env=env,
        check=check,
        text=True,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )


def _collection_nodes(text: str) -> dict[str, list[str]]:
    by_file: dict[str, list[str]] = defaultdict(list)
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if "::" not in line:
            continue
        normalized = line.replace("\\", "/")
        if not normalized.startswith("tests/"):
            continue
        path = normalized.split("::", 1)[0]
        by_file[path].append(normalized)
    return {path: sorted(nodes) for path, nodes in sorted(by_file.items())}


def _is_critical(path: str) -> bool:
    lowered = path.lower()
    return any(marker in lowered for marker in CRITICAL_MARKERS)


def _is_security(path: str) -> bool:
    lowered = path.lower()
    return any(marker in lowered for marker in SECURITY_MARKERS)


def _python_env(repo_root: Path) -> dict[str, str]:
    env = dict(os.environ)
    src = str(repo_root / "src")
    current = env.get("PYTHONPATH")
    env["PYTHONPATH"] = (
        os.pathsep.join((str(repo_root), src, current))
        if current
        else os.pathsep.join((str(repo_root), src))
    )
    return env


def _install_deps(worktree: Path) -> None:
    requirements = [
        worktree / "requirements.txt",
        worktree / "requirements-test.txt",
    ]
    # Older SHAs may predate requirements-test.txt.
    existing = [str(path) for path in requirements if path.is_file()]
    if not existing:
        raise FileNotFoundError(f"no requirements files found under {worktree}")
    command = [sys.executable, "-m", "pip", "install", "-q"]
    for path in existing:
        command.extend(["-r", path])
    if worktree.joinpath("requirements-test.txt").is_file() is False:
        command.extend(["pytest>=8,<9", "pytest-asyncio>=0.23,<1"])
    _run(command, cwd=worktree)


def _collect_pytest(repo_root: Path) -> tuple[str, dict[str, list[str]], list[str]]:
    env = _python_env(repo_root)
    completed = _run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q"],
        cwd=repo_root,
        env=env,
        check=False,
    )
    text = (completed.stdout or "") + ("\n" + completed.stderr if completed.stderr else "")
    errors: list[str] = []
    if completed.returncode != 0:
        errors.append(
            f"pytest --collect-only exited with {completed.returncode}"
        )
    lowered = text.lower()
    if "error during collection" in lowered or "collection interrupted" in lowered:
        errors.append("pytest collection reported errors")
    return text, _collection_nodes(text), errors


def _rename_map(base_sha: str, head_sha: str) -> dict[str, str]:
    completed = _run(
        [
            "git",
            "-c",
            "core.quotepath=false",
            "diff",
            "--name-status",
            "-z",
            "--find-renames=40%",
            base_sha,
            head_sha,
            "--",
            "tests",
        ],
        cwd=REPO_ROOT,
    )
    tokens = (completed.stdout or "").split("\0")
    renamed: dict[str, str] = {}
    index = 0
    while index < len(tokens) and tokens[index]:
        status = tokens[index]
        index += 1
        if status.startswith(("R", "C")):
            old_path = tokens[index].replace("\\", "/")
            new_path = tokens[index + 1].replace("\\", "/")
            index += 2
            renamed[old_path] = new_path
        else:
            index += 1
    return renamed


def build_report(
    *,
    base_sha: str,
    head_sha: str | None = None,
    output_root: Path = DEFAULT_OUTPUT_ROOT,
    skip_worktree_install: bool = False,
) -> dict[str, Any]:
    head = head_sha or _run(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT).stdout.strip()
    base = base_sha.strip()
    if not base:
        raise ValueError("base_sha is required")

    output_root.mkdir(parents=True, exist_ok=True)
    current_text, current_nodes, current_errors = _collect_pytest(REPO_ROOT)
    (output_root / "current_collection.txt").write_text(current_text, encoding="utf-8")

    worktree_parent = Path(tempfile.mkdtemp(prefix="fireagent-test-regression-"))
    worktree = worktree_parent / "baseline"
    try:
        _run(
            ["git", "worktree", "add", "--detach", str(worktree), base],
            cwd=REPO_ROOT,
        )
        if not skip_worktree_install:
            _install_deps(worktree)
        baseline_text, baseline_nodes, baseline_errors = _collect_pytest(worktree)
    finally:
        _run(
            ["git", "worktree", "remove", "--force", str(worktree)],
            cwd=REPO_ROOT,
            check=False,
        )
        shutil.rmtree(worktree_parent, ignore_errors=True)

    (output_root / "baseline_collection.txt").write_text(baseline_text, encoding="utf-8")

    renamed = _rename_map(base, head)
    deleted_unmapped: list[str] = []
    critical_losses: list[dict[str, Any]] = []
    security_losses: list[dict[str, Any]] = []

    for old_path, old_nodes in baseline_nodes.items():
        new_path = renamed.get(old_path, old_path)
        new_nodes = current_nodes.get(new_path, [])
        if new_path not in current_nodes and old_path not in renamed:
            # File disappeared without a detected rename.
            if not (REPO_ROOT / old_path).is_file():
                deleted_unmapped.append(old_path)
                loss = len(old_nodes)
                if loss and _is_critical(old_path):
                    critical_losses.append(
                        {"path": old_path, "lost_nodes": loss, "kind": "deleted_file"}
                    )
                if loss and _is_security(old_path):
                    security_losses.append(
                        {"path": old_path, "lost_nodes": loss, "kind": "deleted_file"}
                    )
                continue
        loss = max(len(old_nodes) - len(new_nodes), 0)
        if loss and _is_critical(old_path):
            critical_losses.append(
                {
                    "path": old_path,
                    "mapped_path": new_path,
                    "lost_nodes": loss,
                    "kind": "node_loss",
                }
            )
        if loss and _is_security(old_path):
            security_losses.append(
                {
                    "path": old_path,
                    "mapped_path": new_path,
                    "lost_nodes": loss,
                    "kind": "node_loss",
                }
            )

    baseline_collected = sum(len(nodes) for nodes in baseline_nodes.values())
    current_collected = sum(len(nodes) for nodes in current_nodes.values())
    collection_errors = [*baseline_errors, *current_errors]

    report: dict[str, Any] = {
        "schema_version": "current-feature-test-regression-v1",
        "base_sha": base,
        "head_sha": head,
        "baseline_collected": baseline_collected,
        "current_collected": current_collected,
        "collection_delta": current_collected - baseline_collected,
        "collection_error_count": len(collection_errors),
        "collection_errors": collection_errors,
        "unmapped_deleted_test_count": len(deleted_unmapped),
        "unmapped_deleted_tests": sorted(deleted_unmapped),
        "critical_test_loss_count": sum(item["lost_nodes"] for item in critical_losses),
        "critical_losses": critical_losses,
        "security_attack_case_loss_count": sum(
            item["lost_nodes"] for item in security_losses
        ),
        "security_losses": security_losses,
        "gate_passed": (
            len(collection_errors) == 0
            and len(deleted_unmapped) == 0
            and not critical_losses
            and not security_losses
            and current_collected >= baseline_collected
        ),
    }
    (output_root / "regression_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-sha", required=True)
    parser.add_argument("--head-sha", default=None)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    parser.add_argument(
        "--skip-worktree-install",
        action="store_true",
        help="Skip pip install inside the baseline worktree (local smoke only).",
    )
    args = parser.parse_args(argv)
    report = build_report(
        base_sha=args.base_sha,
        head_sha=args.head_sha,
        output_root=args.output_root.resolve(),
        skip_worktree_install=args.skip_worktree_install,
    )
    print(
        json.dumps(
            {
                key: report[key]
                for key in (
                    "base_sha",
                    "head_sha",
                    "baseline_collected",
                    "current_collected",
                    "collection_delta",
                    "collection_error_count",
                    "unmapped_deleted_test_count",
                    "critical_test_loss_count",
                    "security_attack_case_loss_count",
                    "gate_passed",
                )
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0 if report["gate_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
