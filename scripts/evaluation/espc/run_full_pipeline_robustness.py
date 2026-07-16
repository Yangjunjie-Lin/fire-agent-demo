from __future__ import annotations

import argparse
import json

from _bootstrap import ROOT

from fire_agent_demo.evaluation.espc.full_pipeline_robustness import (
    build_full_pipeline_attack_cases,
    execute_full_pipeline_attack,
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="artifacts/espc_final_repair/evaluation/robustness_full_pipeline.json")
    args = parser.parse_args()
    rows = [execute_full_pipeline_attack(case) for case in build_full_pipeline_attack_cases()]
    output = {
        "schema_version": "espc-full-pipeline-robustness-v1", "protocol": "complete_pipeline_adversarial_execution",
        "module_level_executed": 0, "full_pipeline_executed": len(rows),
        "passed": sum(item.get("passed") is True for item in rows),
        "failed": sum(item.get("passed") is False for item in rows),
        "not_implemented": sum(item.get("method_status") == "not_implemented" for item in rows),
        "paper_eligible": False, "rows": rows, "real_world_execution_allowed": False,
    }
    path = ROOT / args.output
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(output, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({key: output[key] for key in ("full_pipeline_executed", "passed", "failed", "not_implemented")}, indent=2))
    return 0 if output["failed"] == 0 else 1


raise SystemExit(main())
