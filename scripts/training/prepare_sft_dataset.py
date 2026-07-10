#!/usr/bin/env python3
"""Prepare an SFT dataset from adjudicated FireAgent-Bench cases."""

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

from fire_agent_demo.training.dataset_builder import build_sft_dataset
from fire_agent_demo.training.launcher import load_training_config, validate_training_config


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build FireAgent SFT train/validation JSONL from Gold labels."
    )
    parser.add_argument(
        "--config",
        type=Path,
        required=True,
        help="Training config YAML/JSON (see configs/training/).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Build in memory and print summary without writing dataset files.",
    )
    args = parser.parse_args(argv)

    config = load_training_config(args.config)
    errors = validate_training_config(config)
    if errors:
        print(json.dumps({"ok": False, "schema_errors": errors}, indent=2))
        return 2

    result = build_sft_dataset(
        config,
        repo_root=REPO_ROOT,
        write_outputs=not args.dry_run,
    )
    payload = {
        "ok": result.training_data_ready and not result.leakage_detected,
        "training_data_ready": result.training_data_ready,
        "leakage_detected": result.leakage_detected,
        "blocked_sample_ids": result.blocked_sample_ids,
        "train_count": len(result.train_samples),
        "validation_count": len(result.validation_samples),
        "rejected_count": len(result.rejected),
        "output_dir": str(result.output_dir) if result.output_dir else None,
        "dry_run": bool(args.dry_run),
    }
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    if result.leakage_detected:
        return 3
    if not result.training_data_ready:
        return 4
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
