#!/usr/bin/env python3
"""Generate test_status.md from pytest machine output (JUnit XML)."""

from __future__ import annotations

import argparse
import platform
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUTPUT = (
    REPO_ROOT / "artifacts" / "fireagent_bench_v1" / "paper" / "reports" / "test_status.md"
)

SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.control_planes.evaluation.freeze.path_roots import (  # noqa: E402
    add_path_root_arguments,
    remap_under_root,
    resolve_artifact_root,
    resolve_output_root,
)


def git_sha() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, text=True
        ).strip()
    except Exception:
        return "unknown"


def git_branch() -> str:
    try:
        return subprocess.check_output(
            ["git", "branch", "--show-current"], cwd=REPO_ROOT, text=True
        ).strip()
    except Exception:
        return "unknown"


def git_porcelain() -> list[str]:
    try:
        return [
            line
            for line in subprocess.check_output(
                ["git", "status", "--porcelain"], cwd=REPO_ROOT, text=True
            ).splitlines()
            if line.strip()
        ]
    except Exception:
        return ["<unavailable>"]


def ahead_behind_main() -> str:
    try:
        counts = subprocess.check_output(
            ["git", "rev-list", "--left-right", "--count", "main...HEAD"],
            cwd=REPO_ROOT,
            text=True,
        ).strip()
        behind, ahead = counts.split()
        return f"ahead {ahead} / behind {behind}"
    except Exception:
        return "unknown"


def pytest_version() -> str:
    try:
        return subprocess.check_output(
            [sys.executable, "-m", "pytest", "--version"], text=True
        ).strip()
    except Exception:
        return "unknown"


def parse_junit(path: Path) -> dict[str, Any]:
    root = ET.parse(path).getroot()
    if root.tag == "testsuites":
        suites = list(root.findall("testsuite"))
    else:
        suites = [root]
    total = passed = failed = skipped = 0
    duration = 0.0
    for suite in suites:
        total += int(suite.attrib.get("tests", 0))
        failed += int(suite.attrib.get("failures", 0)) + int(suite.attrib.get("errors", 0))
        skipped += int(suite.attrib.get("skipped", 0))
        duration += float(suite.attrib.get("time", 0.0))
    passed = total - failed - skipped
    return {
        "total": total,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "duration_sec": duration,
    }


def render_markdown(
    *,
    junit_path: Path,
    command: list[str],
    clean_at_start: bool,
    dirty_before: list[str],
    dirty_after: list[str],
    unexpected: list[str],
    artifact_result: str,
) -> str:
    stats = parse_junit(junit_path)
    now = datetime.now(timezone.utc).isoformat()
    return f"""# Test Status

Machine-generated. Do not hand-edit counts.

| Field | Value |
|---|---|
| HEAD SHA | `{git_sha()}` |
| Branch | `{git_branch()}` |
| Timestamp UTC | {now} |
| Source tree clean at start | `{clean_at_start}` |
| Dirty paths before run | {len(dirty_before)} |
| Changed paths after run | {len(dirty_after)} |
| Unexpected changed paths | {len(unexpected)} |
| Exact pytest command | `{" ".join(command)}` |
| Python | {sys.version.split()[0]} |
| Pytest | {pytest_version()} |
| Total | {stats["total"]} |
| Passed | {stats["passed"]} |
| Failed | {stats["failed"]} |
| Skipped | {stats["skipped"]} |
| Duration (s) | {stats["duration_sec"]:.2f} |
| Artifact generation result | {artifact_result} |
| Paid API used | false |
| Real-world execution allowed | false |
| Ahead / behind main | {ahead_behind_main()} |

## Dirty paths before run

{chr(10).join(f"- `{line}`" for line in dirty_before) if dirty_before else "- (none)"}

## Unexpected changed paths

{chr(10).join(f"- `{path}`" for path in unexpected) if unexpected else "- (none)"}
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--junitxml", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--command", nargs=argparse.REMAINDER, default=[])
    parser.add_argument("--clean-at-start", action="store_true")
    parser.add_argument("--artifact-result", default="pending")
    add_path_root_arguments(parser)
    args = parser.parse_args()
    output_root = resolve_output_root(args.output_root)
    artifact_root = resolve_artifact_root(args.artifact_root)
    args.output = remap_under_root(
        args.output,
        kind="artifact",
        output_root=output_root,
        artifact_root=artifact_root,
        repo_root=REPO_ROOT,
    )
    dirty_before = git_porcelain() if not args.clean_at_start else []
    dirty_after = git_porcelain()
    unexpected = [
        line[3:].strip().replace("\\", "/")
        for line in dirty_after
        if not any(
            line[3:].strip().replace("\\", "/").startswith(prefix)
            for prefix in (
                "outputs/",
                "artifacts/fireagent_bench_v1/",
                "artifacts/firebench_interop_v1/",
            )
        )
    ]
    text = render_markdown(
        junit_path=args.junitxml,
        command=args.command,
        clean_at_start=args.clean_at_start,
        dirty_before=dirty_before,
        dirty_after=dirty_after,
        unexpected=unexpected,
        artifact_result=args.artifact_result,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(text, encoding="utf-8")
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
