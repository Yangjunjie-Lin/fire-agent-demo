from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = PROJECT_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.foundation.ingestion_plan import (  # noqa: E402
    DEFAULT_INGESTION_PLAN_PATH,
    DEFAULT_INGESTION_PLAN_REPORT_PATH,
    generate_approved_ingestion_plan,
)
from fire_agent_demo.foundation.review_queue import (  # noqa: E402
    DEFAULT_REVIEW_QUEUE_PATH,
)


def configure_utf8_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate dry-run ingestion plan from approved review queue items."
    )
    parser.add_argument(
        "--review-queue-path",
        default=str(DEFAULT_REVIEW_QUEUE_PATH),
        help="Path to review_queue.jsonl.",
    )
    parser.add_argument(
        "--plan-path",
        default=str(DEFAULT_INGESTION_PLAN_PATH),
        help="Path to approved_ingestion_plan.json.",
    )
    parser.add_argument(
        "--report-path",
        default=str(DEFAULT_INGESTION_PLAN_REPORT_PATH),
        help="Path to approved_ingestion_plan.md.",
    )
    parser.add_argument(
        "--no-persist",
        action="store_true",
        help="Generate summary without writing plan/report files.",
    )
    return parser.parse_args()


def main() -> None:
    configure_utf8_stdout()
    args = parse_args()

    summary = generate_approved_ingestion_plan(
        review_queue_path=args.review_queue_path,
        plan_path=args.plan_path,
        report_path=args.report_path,
        persist=not args.no_persist,
    )

    compact_summary = {
        "stage": summary["stage"],
        "mode": summary["mode"],
        "review_queue_path": summary["review_queue_path"],
        "plan_path": summary["plan_path"],
        "report_path": summary["report_path"],
        "approved_plan_item_count": summary["summary"][
            "approved_plan_item_count"
        ],
        "approved_source_count": summary["summary"]["approved_source_count"],
        "auto_ingestion_allowed": summary["auto_ingestion_allowed"],
        "actual_ingestion_performed": summary["actual_ingestion_performed"],
        "processed_asset_update_allowed": summary[
            "processed_asset_update_allowed"
        ],
        "processed_asset_paths_touched": summary["summary"][
            "processed_asset_paths_touched"
        ],
        "database_update_allowed": summary["summary"][
            "database_update_allowed"
        ],
        "kg_update_allowed": summary["summary"]["kg_update_allowed"],
        "graphrag_index_update_allowed": summary["summary"][
            "graphrag_index_update_allowed"
        ],
        "written_files": summary["written_files"],
        "next_stage": summary["next_stage"],
    }

    print(json.dumps(compact_summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()