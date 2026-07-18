#!/usr/bin/env python3
"""Compute annotation agreement when at least two annotators exist."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "src"))

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.io import read_jsonl
from fire_agent_demo.control_planes.evaluation.fireagent_bench.validation.agreement import compute_agreement


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--annotations", nargs="+", required=True, help="annotator_id:path pairs")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--label-key", default="risk_level")
    args = parser.parse_args()
    by_annotator: dict[str, list] = {}
    for item in args.annotations:
        annotator_id, _, path = item.partition(":")
        by_annotator[annotator_id] = read_jsonl(Path(path))
    report = compute_agreement(by_annotator, label_key=args.label_key)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
