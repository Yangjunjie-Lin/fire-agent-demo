from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.control_planes.resource_refresh.static_update import DEFAULT_WATCHLIST_PATH, load_static_watchlist
from fire_agent_demo.control_planes.resource_refresh.source_quality import summarize_static_watchlist_quality


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect static fire-safety source watchlist quality.")
    parser.add_argument("--watchlist", type=Path, default=DEFAULT_WATCHLIST_PATH)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    sources = load_static_watchlist(args.watchlist)
    report = summarize_static_watchlist_quality(sources)
    payload = json.dumps(report, ensure_ascii=False, indent=2)

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload, encoding="utf-8")

    print(payload)
    if not report.get("passed"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
