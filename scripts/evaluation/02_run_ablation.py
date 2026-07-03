from __future__ import annotations

import argparse
import sys
from pathlib import Path


SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from _core_pipeline import base_flags, configure_import_paths, dump_json


def main() -> None:
    configure_import_paths()
    from fire_agent_demo.evaluation.ablation import ABLATION_MODES, evaluate_ablation_matrix_file

    parser = argparse.ArgumentParser(description="Run deterministic ablation evaluation.")
    parser.add_argument("--dataset", type=Path)
    args = parser.parse_args()

    result = evaluate_ablation_matrix_file(args.dataset) if args.dataset else evaluate_ablation_matrix_file()
    available = set(result.get("ablation_modes") or ABLATION_MODES)
    variant_status = {
        "full_system": {"status": "available", "implemented_as": "full_dynamic_reg"},
        "without_evidence": {"status": "not_available"},
        "without_dynamic_state": {
            "status": "available" if "static_only_no_dynamic_state" in available else "not_available",
            "implemented_as": "static_only_no_dynamic_state",
        },
        "without_safety_checker": {
            "status": "available" if "no_safety_checker_policy" in available else "not_available",
            "implemented_as": "no_safety_checker_policy",
        },
        "without_hitl": {"status": "not_available"},
        "rule_only_baseline": {"status": "not_available"},
    }
    dump_json(
        {
            "stage": "run_ablation_v1",
            "source_stage": result.get("stage"),
            "variants": variant_status,
            "output_metrics": {
                "rule_hit_rate": "not_available",
                "evidence_coverage": "available_in_summary_by_mode",
                "citation_coverage": "not_available",
                "risk_accuracy": "available_as_risk_signal_detection",
                "unsafe_action_block_rate": "available_as_blocked_action_recall",
                "hitl_trigger_correctness": "available_as_hitl_trigger_metric",
                "unsupported_recommendation_rate": "available_as_unsafe_suggestion_rate",
            },
            "summary_by_mode": result.get("summary_by_mode", {}),
            "notes": result.get("notes", []),
            **base_flags(),
        }
    )


if __name__ == "__main__":
    main()
