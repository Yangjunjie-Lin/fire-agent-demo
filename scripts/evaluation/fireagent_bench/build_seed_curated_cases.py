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
    SEED_CURATED_CASES,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.datasets.seed_curated_builder import (
    write_seed_curated_cases,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build seed curated benchmark cases.")
    parser.add_argument("--count", type=int, default=50)
    parser.add_argument(
        "--output",
        type=Path,
        default=SEED_CURATED_CASES,
    )
    args = parser.parse_args()
    path = write_seed_curated_cases(args.output, target_count=max(args.count, 30))
    print(f"Wrote seed curated cases: {path}")


if __name__ == "__main__":
    main()
