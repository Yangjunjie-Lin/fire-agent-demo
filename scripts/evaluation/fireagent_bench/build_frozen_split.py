#!/usr/bin/env python3
"""Build a frozen private split from adjudicated annotation records."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "src"))

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.io import read_jsonl


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--annotations", type=Path, required=True)
    parser.add_argument("--split-name", required=True)
    parser.add_argument("--output-private-path", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--new-version", action="store_true")
    args = parser.parse_args()
    if args.output_private_path.exists() and not args.new_version:
        print("ERROR: frozen split exists; pass --new-version to overwrite", file=sys.stderr)
        return 2
    rows = []
    unresolved = 0
    for record in read_jsonl(args.annotations):
        if record.get("status") != "adjudicated" or not record.get("gold"):
            unresolved += 1
            continue
        rows.append(record)
    if unresolved:
        print(f"ERROR: {unresolved} records not adjudicated with final Gold", file=sys.stderr)
        return 3
    args.output_private_path.parent.mkdir(parents=True, exist_ok=True)
    with args.output_private_path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    manifest = {
        "schema": "fireagent_bench_split_manifest_v1",
        "split_name": args.split_name,
        "case_count": len(rows),
        "split_sha256": sha256_file(args.output_private_path),
        "note": "Private Gold path is local-only; do not commit to public repo.",
    }
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"frozen split cases={len(rows)} manifest={args.manifest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
