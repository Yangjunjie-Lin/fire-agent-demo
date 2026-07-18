from __future__ import annotations

import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
for path in (REPO_ROOT, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from fire_agent_demo.control_planes.evaluation.fireagent_bench.datasets.converters import (
    convert_all_legacy_cases,
)


def main() -> None:
    result = convert_all_legacy_cases()
    counts = result["counts"]
    print(
        "Converted legacy benchmarks: "
        f"dev={counts['dev']}, test_public={counts['test_public']}, "
        f"challenge={counts['challenge']}, total={counts['total']}"
    )


if __name__ == "__main__":
    main()
