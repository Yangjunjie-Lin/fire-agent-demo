from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from fire_agent_demo.behavior import QueryRouter


def main() -> None:
    parser = argparse.ArgumentParser(description="Run steps 1-3: structure, route and assess risk.")
    parser.add_argument("query", nargs="?", default="商场三层起火并有浓烟，两人被困，东侧通道堵塞，请查询处置流程和当前可用出口")
    args = parser.parse_args()
    print(json.dumps(QueryRouter().decide(args.query).to_dict(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
