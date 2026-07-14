#!/usr/bin/env python3
"""Build unreviewed candidate pool entries from local source materials."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "src"))


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-text", type=Path, nargs="*", default=[])
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--source-type", default="accident_report")
    args = parser.parse_args()
    rows = []
    for idx, path in enumerate(args.source_text, start=1):
        text = path.read_text(encoding="utf-8")
        rows.append(
            {
                "candidate_id": f"CAND_{idx:06d}",
                "scenario": text[:2000],
                "language": "zh",
                "source_type": args.source_type,
                "source_ref": str(path.relative_to(REPO_ROOT)).replace("\\", "/"),
                "source_document_sha256": sha256_text(text),
                "scenario_generation_method": "extractive_rewrite",
                "requires_expert_review": True,
                "gold": None,
                "annotation_status": "unreviewed",
            }
        )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} candidates to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
