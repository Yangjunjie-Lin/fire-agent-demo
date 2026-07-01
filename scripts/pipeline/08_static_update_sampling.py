from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = PROJECT_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.foundation.static_update import (  # noqa: E402
    DEFAULT_RAW_ROOT,
    DEFAULT_STATE_PATH,
    DEFAULT_UPDATE_CANDIDATES_PATH,
    DEFAULT_WATCHLIST_PATH,
    load_static_watchlist,
    run_static_update_sampling,
)


SCRAPY_PROJECT_DIR = PROJECT_ROOT / "scrapers" / "fire_scraper"


def configure_utf8_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run one-shot Static Knowledge Refresh sampling."
    )
    parser.add_argument(
        "--watchlist",
        default=str(DEFAULT_WATCHLIST_PATH),
        help="Path to data/sources/static_watchlist.json.",
    )
    parser.add_argument(
        "--raw-root",
        default=str(DEFAULT_RAW_ROOT),
        help="Path to data/raw.",
    )
    parser.add_argument(
        "--state-path",
        default=str(DEFAULT_STATE_PATH),
        help="Runtime state JSON path.",
    )
    parser.add_argument(
        "--candidates-path",
        default=str(DEFAULT_UPDATE_CANDIDATES_PATH),
        help="Runtime update candidates JSONL path.",
    )
    parser.add_argument(
        "--no-persist",
        action="store_true",
        help="Run detection without writing state or candidates.",
    )
    parser.add_argument(
        "--run-crawler",
        action="store_true",
        help="Run Scrapy spiders before hash-based change detection.",
    )
    parser.add_argument(
        "--spiders",
        nargs="*",
        default=None,
        help="Optional spider names to run. Defaults to spiders in watchlist.",
    )
    return parser.parse_args()


def run_scrapy_spiders(spider_names: list[str]) -> list[dict[str, object]]:
    results: list[dict[str, object]] = []

    for spider_name in spider_names:
        metadata_path = (
            PROJECT_ROOT / "data" / "raw" / f"{spider_name}_metadata.jsonl"
        )
        command = [
            sys.executable,
            "-m",
            "scrapy",
            "crawl",
            spider_name,
            "-s",
            "DISABLE_METADATA_PIPELINE=1",
            "-O",
            str(metadata_path),
        ]

        completed = subprocess.run(
            command,
            cwd=SCRAPY_PROJECT_DIR,
            text=True,
            capture_output=True,
            check=False,
        )

        results.append(
            {
                "spider_name": spider_name,
                "returncode": completed.returncode,
                "metadata_path": str(metadata_path),
                "success": completed.returncode == 0,
                "stdout_tail": completed.stdout[-1000:],
                "stderr_tail": completed.stderr[-1000:],
            }
        )

    return results


def main() -> None:
    configure_utf8_stdout()
    args = parse_args()

    crawler_results: list[dict[str, object]] = []

    if args.run_crawler:
        watchlist = load_static_watchlist(args.watchlist)

        if args.spiders:
            spider_names = sorted(set(args.spiders))
        else:
            spider_names = sorted(
                {
                    str(item["spider_name"])
                    for item in watchlist
                    if item.get("spider_name")
                }
            )

        crawler_results = run_scrapy_spiders(spider_names)

    summary = run_static_update_sampling(
        watchlist_path=args.watchlist,
        raw_root=args.raw_root,
        state_path=args.state_path,
        candidates_path=args.candidates_path,
        persist=not args.no_persist,
    )

    compact_summary = {
        "stage": summary["stage"],
        "mode": summary["mode"],
        "watchlist_source_count": summary["watchlist_source_count"],
        "sampled_source_count": summary["sampled_source_count"],
        "new_source_count": summary["new_source_count"],
        "changed_source_count": summary["changed_source_count"],
        "unchanged_source_count": summary["unchanged_source_count"],
        "error_source_count": summary["error_source_count"],
        "candidate_count": summary["candidate_count"],
        "merged_candidate_count": summary["merged_candidate_count"],
        "crawler_run_requested": args.run_crawler,
        "crawler_results": crawler_results,
        "auto_ingestion_allowed": summary["auto_ingestion_allowed"],
        "processed_asset_update_allowed": summary[
            "processed_asset_update_allowed"
        ],
        "processed_asset_paths_touched": summary[
            "processed_asset_paths_touched"
        ],
        "candidate_path": summary["candidate_path"],
        "state_path": summary["state_path"],
        "next_stage": summary["next_stage"],
    }

    print(json.dumps(compact_summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
