#!/usr/bin/env python3
"""Run (or preflight/dry-run) FireAgent QLoRA SFT training."""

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

from fire_agent_demo.training.launcher import load_training_config, run_training


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="FireAgent SFT launcher (readiness-gated; no auto model download)."
    )
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument(
        "--preflight-only",
        action="store_true",
        help="Validate config/readiness only; do not train or load models.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Plan training without downloading models or initializing large models.",
    )
    args = parser.parse_args(argv)

    if args.preflight_only and args.dry_run:
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": "use either --preflight-only or --dry-run, not both",
                },
                indent=2,
            )
        )
        return 2

    config = load_training_config(args.config)
    result = run_training(
        config,
        repo_root=REPO_ROOT,
        dry_run=bool(args.dry_run),
        preflight_only=bool(args.preflight_only),
        allow_model_download=False,
    )

    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))

    if args.preflight_only:
        return 0 if result["status"].startswith("preflight_ok") else 1
    if args.dry_run:
        return 0 if result["status"] == "dry_run_ok" else 1

    readiness = result.get("readiness") or {}
    if not readiness.get("can_start_training"):
        return 3
    if result.get("training_started"):
        return 0
    return 4


if __name__ == "__main__":
    raise SystemExit(main())
