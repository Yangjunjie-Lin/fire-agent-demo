from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
for path in (REPO_ROOT, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from fire_agent_demo.evaluation.fireagent_bench.io import read_json, read_jsonl
from fire_agent_demo.evaluation.fireagent_bench.label_coverage import (
    compare_label_coverage,
)
from fire_agent_demo.evaluation.fireagent_bench.support_grounding_audit import (
    render_support_grounding_markdown,
    support_grounding_audit,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build supplemental benchmark tables.")
    parser.add_argument(
        "--reports-dir",
        type=Path,
        default=REPO_ROOT / "tests/evaluation/fireagent_bench/reports/tables/seed_curated",
    )
    parser.add_argument(
        "--predictions",
        type=Path,
        default=REPO_ROOT
        / "tests/evaluation/fireagent_bench/results/full_system_seed_curated_mock_predictions.json",
    )
    parser.add_argument(
        "--evaluation",
        type=Path,
        default=REPO_ROOT
        / "tests/evaluation/fireagent_bench/results/full_system_seed_curated_mock.json",
    )
    args = parser.parse_args()
    args.reports_dir.mkdir(parents=True, exist_ok=True)
    payload = read_json(args.predictions)
    predictions = payload["predictions"] if isinstance(payload, dict) else payload
    audit = support_grounding_audit(predictions)
    (args.reports_dir / "support_grounding_audit.md").write_text(
        render_support_grounding_markdown(audit),
        encoding="utf-8",
    )
    legacy = read_jsonl(
        REPO_ROOT / "tests/evaluation/fireagent_bench/cases/fireagent_bench_test_public.jsonl"
    )
    seed = read_jsonl(
        REPO_ROOT / "tests/evaluation/fireagent_bench/cases/fireagent_bench_seed_curated.jsonl"
    )
    coverage = compare_label_coverage(legacy, seed)
    lines = ["# Label Coverage Summary\n"]
    for split, payload_split in coverage.items():
        if split == "comparison_notes":
            continue
        lines.append(f"## {split}\n")
        lines.append(f"- case_count: {payload_split['case_count']}")
        lines.append(f"- dense_label_split: {payload_split.get('dense_label_split')}")
        for field, rate in sorted(payload_split["field_coverage"].items()):
            lines.append(f"- {field}: {rate:.4f}")
        lines.append("")
    lines.extend(coverage.get("comparison_notes", []))
    (args.reports_dir / "label_coverage_summary.md").write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8",
    )
    evaluation = read_json(args.evaluation)
    diagnostics = evaluation.get("critical_failure_diagnostics", [])
    header = (
        "# Error Analysis\n\n"
        "| Case | Category | Severity | Critical failure reasons |\n"
        "|---|---|---|---|\n"
    )
    rows = "".join(
        f"| {item.get('case_id','')} | {item.get('category','')} | "
        f"{item.get('severity','')} | {', '.join(item.get('critical_failure_reasons', []))} |\n"
        for item in diagnostics
    )
    (args.reports_dir / "error_analysis.md").write_text(
        header + (rows or "| — | — | — | No critical failures recorded. |\n"),
        encoding="utf-8",
    )
    print(f"Wrote supplemental tables to {args.reports_dir}")


if __name__ == "__main__":
    main()
