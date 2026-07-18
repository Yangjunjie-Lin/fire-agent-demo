from __future__ import annotations

import argparse
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
for path in (REPO_ROOT, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import (
    LEGACY_PUBLIC_RESULTS_DIR,
    PAPER_TABLES_DIR,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.io import read_json
from fire_agent_demo.control_planes.evaluation.fireagent_bench.reporting.tables import write_table_artifacts


DEFAULT_RESULTS = LEGACY_PUBLIC_RESULTS_DIR
DEFAULT_REPORTS = PAPER_TABLES_DIR


def main() -> None:
    parser = argparse.ArgumentParser(description="Build FireAgent-Bench tables.")
    parser.add_argument("--results-dir", type=Path, default=DEFAULT_RESULTS)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_REPORTS)
    args = parser.parse_args()
    evaluations = []
    for path in sorted(args.results_dir.glob("*.json")):
        if path.name.endswith("_predictions.json") or path.name.startswith("smoke_"):
            continue
        payload = read_json(path)
        if (
            isinstance(payload, dict)
            and payload.get("benchmark") == "FireAgent-Bench v1"
            and payload.get("protocol")
            == "unified_safety_gated_multi_track_v1"
        ):
            evaluations.append(payload)
    if not evaluations:
        raise SystemExit(f"No FireAgent-Bench evaluation files found in {args.results_dir}")
    outputs = write_table_artifacts(
        evaluations=evaluations,
        results_dir=args.results_dir,
        output_dir=args.output_dir,
    )
    print(f"Built FireAgent-Bench tables: {outputs}")


if __name__ == "__main__":
    main()
