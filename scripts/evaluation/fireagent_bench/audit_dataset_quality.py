#!/usr/bin/env python3
"""Audit dataset quality for a FireAgent-Bench split."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "src"))

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.io import read_jsonl
from fire_agent_demo.control_planes.evaluation.fireagent_bench.validation.dataset_quality import audit_cases
from fire_agent_demo.control_planes.evaluation.freeze.path_roots import (
    add_path_root_arguments,
    remap_under_root,
    resolve_artifact_root,
    resolve_output_root,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--split-name", default=None)
    parser.add_argument(
        "--other-splits",
        nargs="*",
        default=[],
        help="Pairs split_name:path for cross-split overlap checks.",
    )
    add_path_root_arguments(parser)
    args = parser.parse_args()
    output_root = resolve_output_root(args.output_root)
    artifact_root = resolve_artifact_root(args.artifact_root)
    args.output = remap_under_root(
        args.output,
        kind="output",
        output_root=output_root,
        artifact_root=artifact_root,
        repo_root=REPO_ROOT,
    )
    cases = read_jsonl(args.cases)
    split_name = args.split_name or args.cases.stem
    other_splits: dict[str, list] = {}
    for item in args.other_splits:
        name, _, path = item.partition(":")
        if path:
            other_splits[name] = read_jsonl(Path(path))
    report = audit_cases(cases, split_name=split_name, other_splits=other_splits)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {args.output} quality_status={report.get('quality_status')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
