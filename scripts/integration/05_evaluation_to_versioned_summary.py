from __future__ import annotations

import argparse
import sys
from pathlib import Path


SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from _admin_smoke import add_demo_app_args, create_demo_app, dump_json, load_admin_module


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluation preview to versioned reporting check.")
    add_demo_app_args(parser)
    args = parser.parse_args()

    module = load_admin_module()
    offline_summary = module.build_offline_knowledge_dry_run(module.REPO_ROOT)
    app = create_demo_app(
        operator=args.operator,
        admin_password=args.admin_password,
        write_runtime_records=args.runtime_write,
    )
    app.new_incident(args.scenario)
    app.run_integrated()
    result = app.evaluation_preview(offline_dry_run_summary=offline_summary)
    versioned = (result.get("summary") or {}).get("versioned_evaluation_summary") or {}
    dump_json(
        {
            "stage": "integration_evaluation_to_versioned_summary_v1",
            "capability_id": "evaluation_ablation",
            "source_link_summary": versioned.get("source_link_summary"),
            "metric_group_summary": versioned.get("metric_group_summary"),
            "evaluation_readiness": versioned.get("evaluation_readiness"),
            "research_demo_only": True,
            "real_world_execution_allowed": False,
            "processed_assets_modified": False,
        }
    )


if __name__ == "__main__":
    main()

