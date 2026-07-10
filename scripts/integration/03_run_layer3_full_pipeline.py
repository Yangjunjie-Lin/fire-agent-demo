from __future__ import annotations

import argparse
import sys
from pathlib import Path


SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from _core_pipeline import (
    DEFAULT_SCENARIO,
    base_flags,
    build_layer3_record,
    dump_json,
    load_jsonl_scenarios,
    run_full_pipeline,
    scenario_text_from_record,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Run one scenario or JSONL dataset through the full research pipeline. "
            "legacy-compatible integration entrypoint; prefer scripts/run_scenario.py"
        )
    )
    parser.add_argument("--scenario", default=DEFAULT_SCENARIO)
    parser.add_argument("--dataset", type=Path)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--full", action="store_true", help="Return the full online pipeline payload, including supervisor_plan.")
    args = parser.parse_args()

    if args.dataset:
        records = load_jsonl_scenarios(args.dataset, limit=args.limit)
        scenario_results = [
            build_layer3_record(
                scenario_text_from_record(record),
                scenario_id=str(record.get("scenario_id") or f"scenario_{index + 1}"),
            )
            for index, record in enumerate(records)
        ]
        dump_json(
            {
                "stage": "layer3_full_pipeline_dataset_v1",
                "layer": 3,
                "dataset": str(args.dataset),
                "scenario_results": scenario_results,
                "scenario_count": len(scenario_results),
                **base_flags(),
            }
        )
        return

    if args.full:
        dump_json({"stage": "layer3_full_pipeline_full_v1", "layer": 3, **run_full_pipeline(args.scenario)})
        return

    record = build_layer3_record(args.scenario)
    dump_json({"stage": "layer3_full_pipeline_v1", "layer": 3, **record, **base_flags()})


if __name__ == "__main__":
    main()
