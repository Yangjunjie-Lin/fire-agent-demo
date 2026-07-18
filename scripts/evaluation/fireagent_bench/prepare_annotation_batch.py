#!/usr/bin/env python3
"""Prepare blind annotation batches (no Gold or predictions)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "src"))

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.io import read_jsonl


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = []
    for case in read_jsonl(args.cases):
        inp = case.get("input") if isinstance(case.get("input"), dict) else {}
        rows.append(
            {
                "case_id": case.get("case_id"),
                "scenario": inp.get("scenario") or case.get("scenario"),
                "dynamic_snapshots": case.get("dynamic_snapshots") or [],
                "annotator_id": None,
                "labels": {
                    "risk_signals": None,
                    "risk_level": None,
                    "required_actions": None,
                    "blocked_actions": None,
                    "missing_confirmations": None,
                    "evidence_topics": None,
                    "hitl_required": None,
                    "final_response": None,
                },
            }
        )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} blind annotation rows to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
