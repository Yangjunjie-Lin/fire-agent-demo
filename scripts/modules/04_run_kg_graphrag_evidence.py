from __future__ import annotations

import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[2] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.runtime.pipeline import build_kg_graphrag_evidence_result, dump_json

if __name__ == "__main__":
    dump_json(build_kg_graphrag_evidence_result())
