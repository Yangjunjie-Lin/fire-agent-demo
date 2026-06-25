from __future__ import annotations

import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "src"))

from fire_agent_demo.evidence_retriever import retrieve_evidence
from fire_agent_demo.scenario_parser import parse_incident


def main() -> None:
    if len(sys.argv) > 1:
        query = " ".join(sys.argv[1:])
    else:
        query = (
            "购物中心A三楼电气间起火，现场浓烟较大，"
            "疑似有人被困，东侧疏散通道被杂物堵塞。"
        )

    incident = parse_incident(query)
    result = retrieve_evidence(incident, top_k=8)

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
