from __future__ import annotations

import argparse
import sys
from pathlib import Path


SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from _admin_smoke import add_demo_app_args, create_demo_app, dump_json


def main() -> None:
    parser = argparse.ArgumentParser(description="Versioned evaluation reporting smoke test.")
    add_demo_app_args(parser)
    args = parser.parse_args()

    app = create_demo_app(
        operator=args.operator,
        admin_password=args.admin_password,
        write_runtime_records=args.runtime_write,
    )
    evaluation_result = app.evaluation_preview()
    summary = evaluation_result.get("summary") or {}
    dump_json(
        {
            "stage": "smoke_versioned_evaluation_summary_v1",
            "capability_id": "evaluation_ablation",
            "mode": "preview",
            "versioned_evaluation_summary": summary.get("versioned_evaluation_summary"),
            "research_demo_only": True,
            "real_world_execution_allowed": False,
            "allow_llm": False,
            "allow_persist": False,
            "automatic_ingestion_performed": False,
            "processed_assets_modified": False,
        }
    )


if __name__ == "__main__":
    main()

