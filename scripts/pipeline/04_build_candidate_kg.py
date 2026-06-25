from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "src"))

from fire_agent_demo.database import connect_database, initialize_database
from fire_agent_demo.kg_builder import build_candidate_kg


def main() -> None:
    parser = argparse.ArgumentParser(description="Build an evidence-backed candidate Fire KG.")
    parser.add_argument("--database", type=Path, default=REPO_ROOT / "data" / "processed" / "fire_agent.db")
    args = parser.parse_args()
    connection = connect_database(args.database)
    initialize_database(connection)
    print(json.dumps(build_candidate_kg(connection), ensure_ascii=False, indent=2))
    connection.close()


if __name__ == "__main__":
    main()
