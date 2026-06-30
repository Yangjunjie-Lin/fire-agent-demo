from __future__ import annotations

import argparse
import json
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
    run_static_update_sampling,
)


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
    return parser.parse_args()


def main() -> None:
    configure_utf8_stdout()
    args = parse_args()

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