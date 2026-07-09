"""LEGACY COMPATIBILITY EVALUATOR.

Retained for deterministic scenario-matrix regression. New benchmark work
should use ``scripts/evaluation/fireagent_bench/``.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from _core_pipeline import (
    base_flags,
    build_layer3_record,
    configure_import_paths,
    dump_json,
    load_jsonl_scenarios,
    scenario_text_from_record,
)


def main() -> None:
    configure_import_paths()
    from fire_agent_demo.evaluation.scenario_matrix import evaluate_scenario_matrix_file

    parser = argparse.ArgumentParser(description="Run scenario matrix evaluation.")
    parser.add_argument("--dataset", type=Path)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()

    if args.dataset and args.dataset.suffix == ".jsonl":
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
                "stage": "run_scenario_matrix_jsonl_v1",
                "scenario_results": scenario_results,
                "aggregate_metrics": {"scenario_count": len(scenario_results)},
                **base_flags(),
            }
        )
        return

    result = evaluate_scenario_matrix_file(args.dataset) if args.dataset else evaluate_scenario_matrix_file()
    if args.limit is not None:
        result["scenario_results"] = result.get("scenario_results", [])[: args.limit]
        result["summary"] = {**result.get("summary", {}), "limited_to": args.limit}
    dump_json(
        {
            "stage": "run_scenario_matrix_v1",
            "scenario_results": result.get("scenario_results", []),
            "aggregate_metrics": result.get("summary", {}),
            "source_stage": result.get("stage"),
            **base_flags(),
        }
    )


if __name__ == "__main__":
    main()
