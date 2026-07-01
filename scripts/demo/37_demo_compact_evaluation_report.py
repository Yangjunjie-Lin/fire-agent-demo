from __future__ import annotations

import json
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.evaluation.report import (  # noqa: E402
    generate_evaluation_report_files,
)


def _configure_utf8_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def main() -> None:
    _configure_utf8_stdout()

    result = generate_evaluation_report_files()

    compact_output = {
        "stage": result["stage"],
        "evaluation_type": result["evaluation_type"],
        "matrix_path": result["matrix_path"],
        "output_dir": result["output_dir"],
        "written_files": result["written_files"],
        "summary": {
            "matrix_stage": result["summary"]["matrix_stage"],
            "ablation_modes": result["summary"]["ablation_modes"],
            "summary_by_mode": result["summary"]["summary_by_mode"],
            "operator_boundary_by_mode": result["summary"][
                "operator_boundary_by_mode"
            ],
            "notes": result["summary"]["notes"],
        },
    }

    print(json.dumps(compact_output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
