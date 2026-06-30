from __future__ import annotations

import json
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.evaluation.scenario_matrix import (  # noqa: E402
    DEFAULT_SCENARIO_MATRIX_PATH,
    evaluate_scenario,
    evaluate_scenario_matrix,
    evaluate_scenario_matrix_file,
    load_scenario_matrix,
    summarize_evaluation,
)


def _configure_utf8_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def main() -> None:
    _configure_utf8_stdout()

    matrix = load_scenario_matrix(DEFAULT_SCENARIO_MATRIX_PATH)
    result = evaluate_scenario_matrix(matrix)

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()