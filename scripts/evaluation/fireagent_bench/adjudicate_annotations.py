#!/usr/bin/env python3
"""Summarize annotation disagreements and emit adjudication template."""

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
    parser.add_argument("--annotations", nargs="+", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    by_annotator: dict[str, dict[str, dict]] = {}
    for item in args.annotations:
        annotator_id, _, path = item.partition(":")
        by_annotator[annotator_id] = {row["case_id"]: row for row in read_jsonl(Path(path))}
    annotators = list(by_annotator)
    if len(annotators) < 2:
        report = {
            "adjudication_available": False,
            "reason": "insufficient_independent_annotators",
        }
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        return 0
    a, b = annotators[0], annotators[1]
    disagreements = []
    for case_id in sorted(set(by_annotator[a]) & set(by_annotator[b])):
        la = by_annotator[a][case_id].get("labels") or {}
        lb = by_annotator[b][case_id].get("labels") or {}
        if la != lb:
            disagreements.append(
                {
                    "case_id": case_id,
                    "annotator_labels": {a: la, b: lb},
                    "adjudicated_labels": None,
                    "adjudicator_id": None,
                    "status": "unresolved",
                }
            )
    report = {
        "adjudication_available": True,
        "disagreement_count": len(disagreements),
        "disagreements": disagreements,
        "note": "Adjudicator must fill adjudicated_labels; no automatic resolution.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"disagreements={len(disagreements)} output={args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
