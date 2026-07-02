from __future__ import annotations

import json
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.evaluation.ablation import (  # noqa: E402
    build_compact_ablation_report,
    evaluate_ablation_matrix_file,
)


def _configure_utf8_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def main() -> None:
    _configure_utf8_stdout()

    result = evaluate_ablation_matrix_file()
    compact_report = build_compact_ablation_report(result)

    print(json.dumps(compact_report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
