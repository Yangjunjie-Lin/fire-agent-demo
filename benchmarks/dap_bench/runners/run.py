"""One-command DAP-Bench dataset, prediction, and optional evaluation entrypoint."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Iterable

from ..baselines import METHOD_IDS
from ..dataset import build_instances, write_dataset
from .runner import BenchmarkRunConfig, DAPBenchRunner

CONFIGS = {
    "smoke": {"split": "development", "max_instances": 24, "methods": METHOD_IDS},
    "formal": {"split": "formal", "max_instances": None, "methods": ("A-CHAM", "Threshold Router", "Classical Plan Repair", "Full Pipeline Re-run")},
    "development": {"split": "development", "max_instances": None, "methods": METHOD_IDS},
    "full_internal": {"split": "all_non_hidden", "max_instances": None, "methods": METHOD_IDS},
    "external_blackbox": {"split": "development", "max_instances": None, "methods": ("Prompt-only LLM", "Full LLM Replanning", "A-CHAM")},
    "hidden_final": {"split": "hidden_final_test", "max_instances": None, "methods": METHOD_IDS},
}


def run_config(config_id: str, *, methods: Iterable[str] | None = None, output_root: str | Path = "artifacts/dap_bench/runs") -> list[dict]:
    if config_id not in CONFIGS:
        raise KeyError(f"unknown run config: {config_id}")
    spec = CONFIGS[config_id]
    instances = build_instances()
    data_root = Path("benchmarks/dap_bench/data/v1")
    write_dataset(instances, data_root)
    runner = DAPBenchRunner(instances=instances, output_root=output_root)
    selected_methods = tuple(methods or spec["methods"])
    results: list[dict] = []
    for method_id in selected_methods:
        run = runner.run(
            method_id=method_id,
            split_id=str(spec["split"]),
            config=BenchmarkRunConfig(
                config_id=config_id,
                max_instances=spec["max_instances"],
                include_hidden=config_id in {"formal", "hidden_final"},
            ),
        )
        results.append(run)
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", choices=tuple(CONFIGS), required=True)
    parser.add_argument("--method", action="append", choices=METHOD_IDS)
    parser.add_argument("--output-root", default="artifacts/dap_bench/runs")
    args = parser.parse_args()
    results = run_config(args.config, methods=args.method, output_root=args.output_root)
    print(json.dumps({"config": args.config, "runs": results}, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
