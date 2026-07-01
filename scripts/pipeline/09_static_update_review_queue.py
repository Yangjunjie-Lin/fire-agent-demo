from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = PROJECT_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.foundation.review_queue import (  # noqa: E402
    DEFAULT_REVIEW_QUEUE_PATH,
    generate_review_queue,
)
from fire_agent_demo.foundation.static_update import (  # noqa: E402
    DEFAULT_UPDATE_CANDIDATES_PATH,
)


def configure_utf8_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate human review queue from static update candidates."
    )
    parser.add_argument(
        "--candidates-path",
        default=str(DEFAULT_UPDATE_CANDIDATES_PATH),
        help="Path to update_candidates.jsonl.",
    )
    parser.add_argument(
        "--review-queue-path",
        default=str(DEFAULT_REVIEW_QUEUE_PATH),
        help="Path to review_queue.jsonl.",
    )
    parser.add_argument(
        "--no-llm",
        action="store_true",
        help="Force deterministic fallback review.",
    )
    parser.add_argument(
        "--no-persist",
        action="store_true",
        help="Run without writing review_queue.jsonl.",
    )
    return parser.parse_args()


def main() -> None:
    configure_utf8_stdout()
    args = parse_args()

    summary = generate_review_queue(
        candidates_path=args.candidates_path,
        review_queue_path=args.review_queue_path,
        use_llm=not args.no_llm,
        persist=not args.no_persist,
    )

    compact_summary = {
        "stage": summary["stage"],
        "mode": summary["mode"],
        "candidate_count": summary["candidate_count"],
        "review_item_count": summary["review_item_count"],
        "generated_review_item_count": summary["generated_review_item_count"],
        "merged_review_item_count": summary["merged_review_item_count"],
        "pending_count": summary["pending_count"],
        "approved_count": summary["approved_count"],
        "rejected_count": summary["rejected_count"],
        "needs_revision_count": summary["needs_revision_count"],
        "auto_ingestion_allowed": summary["auto_ingestion_allowed"],
        "processed_asset_update_allowed": summary[
            "processed_asset_update_allowed"
        ],
        "review_queue_path": summary["review_queue_path"],
        "next_stage": summary["next_stage"],
    }

    print(json.dumps(compact_summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
