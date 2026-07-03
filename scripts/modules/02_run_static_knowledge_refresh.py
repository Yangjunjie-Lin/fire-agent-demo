from __future__ import annotations

import argparse
import sys
from pathlib import Path


SCRIPTS_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = Path(__file__).resolve().parents[2] / "src"
for path in (SCRIPTS_DIR, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from _core_pipeline import dump_json
from fire_agent_demo.foundation.static_refresh_workflow import (
    decide_review_item,
    list_review_items,
    normalize_action,
    refresh_static_knowledge,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Controlled Static Knowledge Refresh: crawl selected sources, "
            "generate update candidates, build a pending human-review queue, "
            "and record approve/reject audit decisions."
        )
    )
    parser.add_argument(
        "action",
        nargs="?",
        default="refresh",
        help="refresh/一键刷新, pending/待审核, approve/同意, reject/拒绝",
    )
    parser.add_argument(
        "--category",
        action="append",
        help="Filter source category: regulation/法规, case/事故, sop. Can be repeated or comma-separated.",
    )
    parser.add_argument(
        "--spider",
        action="append",
        help="Run only selected spider name, such as mem_policy, mem_accident, scdf_docs.",
    )
    parser.add_argument(
        "--skip-crawl",
        action="store_true",
        help="Skip Scrapy crawling and use existing data/raw files and metadata.",
    )
    parser.add_argument(
        "--use-llm",
        action="store_true",
        help="Use optional LLM triage if API config exists. Human approval is still required.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Do not persist refresh candidates or review queue files for refresh action.",
    )
    parser.add_argument(
        "--timeout-seconds",
        type=int,
        default=180,
        help="Timeout per spider when crawling.",
    )
    parser.add_argument(
        "--candidate-id",
        help="Candidate ID for approve/reject actions, for example UPD_XXXXXXXXXXXXXXX.",
    )
    parser.add_argument(
        "--reviewer",
        default="manual_reviewer",
        help="Reviewer name recorded for approve/reject actions.",
    )
    parser.add_argument(
        "--notes",
        default="",
        help="Human review notes for approve/reject actions.",
    )
    parser.add_argument(
        "--status",
        default="pending",
        help="Status filter for pending/list action. Use empty string to show all.",
    )
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    action = normalize_action(args.action)

    if action == "refresh":
        dump_json(
            refresh_static_knowledge(
                crawl=not args.skip_crawl,
                categories=args.category,
                spiders=args.spider,
                use_llm=args.use_llm,
                persist=not args.dry_run,
                timeout_seconds=args.timeout_seconds,
            )
        )
        return

    if action == "pending":
        status = args.status or None
        dump_json(
            list_review_items(
                status=status,
                category=args.category[0] if args.category else None,
            )
        )
        return

    if action in {"approve", "reject"}:
        if not args.candidate_id:
            parser.error("approve/reject requires --candidate-id")
        dump_json(
            decide_review_item(
                candidate_id=args.candidate_id,
                decision=action,
                reviewer=args.reviewer,
                review_notes=args.notes,
            )
        )
        return

    parser.error(f"Unknown action: {args.action}")


if __name__ == "__main__":
    main()
