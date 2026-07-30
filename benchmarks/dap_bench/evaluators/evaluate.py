"""CLI for post-hoc evaluation of an immutable prediction run."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .evaluator import evaluate_run


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", required=True)
    parser.add_argument("--gold", default="benchmarks/dap_bench/data/v1/gold/instances.jsonl")
    args = parser.parse_args()
    run_dir = Path(args.run_dir)
    summary = evaluate_run(predictions_path=run_dir / "predictions.jsonl", gold_path=args.gold, output_dir=run_dir)
    print(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
