from __future__ import annotations

import sys
from pathlib import Path


SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from _core_pipeline import build_offline_knowledge_foundation_result, dump_json


def main() -> None:
    dump_json(build_offline_knowledge_foundation_result())


if __name__ == "__main__":
    main()
