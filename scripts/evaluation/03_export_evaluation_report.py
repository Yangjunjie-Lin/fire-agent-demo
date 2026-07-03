from __future__ import annotations

import argparse
import sys
from pathlib import Path


SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from _core_pipeline import base_flags, configure_import_paths, dump_json


def main() -> None:
    configure_import_paths()
    from fire_agent_demo.evaluation.ablation import evaluate_ablation_matrix_file
    from fire_agent_demo.evaluation.report import (
        build_compact_evaluation_summary,
        build_markdown_evaluation_report,
    )

    parser = argparse.ArgumentParser(description="Export concise evaluation report.")
    parser.add_argument("--dataset", type=Path)
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    args = parser.parse_args()

    ablation_result = evaluate_ablation_matrix_file(args.dataset) if args.dataset else evaluate_ablation_matrix_file()
    if args.format == "markdown":
        print(build_markdown_evaluation_report(ablation_result))
        return

    dump_json(
        {
            "stage": "export_evaluation_report_v1",
            "summary": build_compact_evaluation_summary(ablation_result),
            "markdown_available": True,
            **base_flags(),
        }
    )


if __name__ == "__main__":
    main()
