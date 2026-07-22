"""Export separately adjudicated expert Gold with immutable checksums."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text(
        "".join(
            json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            + "\n"
            for row in rows
        ),
        encoding="utf-8",
    )


def export_gold(
    adjudicated_path: Path,
    log_path: Path,
    source_a: Path,
    source_b: Path,
    output_path: Path,
    manifest_path: Path,
) -> dict[str, Any]:
    rows = load_jsonl(adjudicated_path)
    if len(rows) != 120:
        raise ValueError(f"expert Gold requires 120 adjudicated records, found {len(rows)}")
    if any(any(value is None for value in row.values()) for row in rows):
        raise ValueError("adjudicated records contain null values")
    write_jsonl(output_path, rows)
    manifest = {
        "schema_version": "expert-gold-manifest-v1",
        "status": "COMPLETE",
        "record_count": len(rows),
        "expert_gold_sha256": sha256(output_path),
        "adjudication_log_sha256": sha256(log_path),
        "source_annotation_checksums": {
            "annotator_a_sha256": sha256(source_a),
            "annotator_b_sha256": sha256(source_b),
        },
    }
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adjudicated", type=Path, required=True)
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--annotator-a", type=Path, required=True)
    parser.add_argument("--annotator-b", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    manifest = export_gold(
        args.adjudicated,
        args.log,
        args.annotator_a,
        args.annotator_b,
        args.output,
        args.manifest,
    )
    print(json.dumps(manifest, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
