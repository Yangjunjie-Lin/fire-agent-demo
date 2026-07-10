#!/usr/bin/env python3
"""Validate FireAgent training readiness gates."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src"
for path in (REPO_ROOT, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from fire_agent_demo.training.launcher import (
    assess_training_readiness,
    load_training_config,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Emit training readiness JSON (infrastructure/data/model/GPU)."
    )
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional path to write the readiness report JSON.",
    )
    args = parser.parse_args(argv)

    config = load_training_config(args.config)
    report = assess_training_readiness(config, repo_root=REPO_ROOT)
    # Stable top-level keys required by the training contract.
    payload = {
        "training_infrastructure_ready": report["training_infrastructure_ready"],
        "training_data_ready": report["training_data_ready"],
        "model_resource_ready": report["model_resource_ready"],
        "gpu_resource_ready": report["gpu_resource_ready"],
        "can_start_training": report["can_start_training"],
        "blockers": report["blockers"],
        "details": report,
    }
    text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0 if report["training_infrastructure_ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
