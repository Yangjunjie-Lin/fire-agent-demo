from __future__ import annotations

import argparse
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
for path in (REPO_ROOT, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import (
    SEED_CURATED_CASES,
    SEED_CURATED_EVAL,
    SEED_CURATED_PREDICTIONS,
    SEED_CURATED_TABLES_DIR,
    TEST_PUBLIC_CASES,
    require_file,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.reporting.error_analysis_report import (
    render_seed_error_analysis,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.io import read_json, read_jsonl
from fire_agent_demo.control_planes.evaluation.fireagent_bench.scoring.label_coverage import (
    compare_label_coverage,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.validation.support_grounding_audit import (
    render_support_grounding_markdown,
    support_grounding_audit,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.reporting.tables import render_diagnostics_markdown
from fire_agent_demo.control_planes.evaluation.freeze.path_roots import (
    add_path_root_arguments,
    remap_under_root,
    resolve_artifact_root,
    resolve_output_root,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build supplemental benchmark tables.")
    parser.add_argument(
        "--reports-dir",
        type=Path,
        default=SEED_CURATED_TABLES_DIR,
    )
    parser.add_argument(
        "--predictions",
        type=Path,
        default=SEED_CURATED_PREDICTIONS,
    )
    parser.add_argument(
        "--evaluation",
        type=Path,
        default=SEED_CURATED_EVAL,
    )
    add_path_root_arguments(parser)
    args = parser.parse_args()
    output_root = resolve_output_root(args.output_root)
    artifact_root = resolve_artifact_root(args.artifact_root)
    args.predictions = remap_under_root(
        args.predictions,
        kind="output",
        output_root=output_root,
        artifact_root=artifact_root,
        repo_root=REPO_ROOT,
    )
    args.evaluation = remap_under_root(
        args.evaluation,
        kind="output",
        output_root=output_root,
        artifact_root=artifact_root,
        repo_root=REPO_ROOT,
    )
    args.reports_dir = remap_under_root(
        args.reports_dir,
        kind="artifact",
        output_root=output_root,
        artifact_root=artifact_root,
        repo_root=REPO_ROOT,
    )
    require_file(args.predictions, label="seed_curated predictions JSON")
    require_file(args.evaluation, label="seed_curated evaluation JSON")
    args.reports_dir.mkdir(parents=True, exist_ok=True)
    payload = read_json(args.predictions)
    predictions = payload["predictions"] if isinstance(payload, dict) else payload
    audit = support_grounding_audit(predictions)
    support_md = render_support_grounding_markdown(audit)
    support_md += (
        "\n\n## Interpretation\n\n"
        "`action_support_coverage`: each action has at least one valid supporting "
        "reference from rule, retrieved evidence, or dynamic state.\n\n"
        "`evidence_action_coverage`: each action has direct support from retrieved "
        "evidence chunks specifically. High action_support_coverage with lower "
        "evidence_action_coverage means actions are often grounded in rules or "
        "dynamic state rather than retrieved evidence chunks.\n"
    )
    (args.reports_dir / "support_grounding_audit.md").write_text(
        support_md,
        encoding="utf-8",
    )
    legacy = read_jsonl(TEST_PUBLIC_CASES)
    seed = read_jsonl(SEED_CURATED_CASES)
    coverage = compare_label_coverage(legacy, seed)
    lines = ["# Label Coverage Summary\n"]
    for split, payload_split in coverage.items():
        if split == "comparison_notes":
            continue
        lines.append(f"## {split}\n")
        lines.append(f"- case_count: {payload_split['case_count']}")
        lines.append(f"- dense_label_split: {payload_split.get('dense_label_split')}")
        lines.append(
            "- label_source: manual_curated_from_public_rules_and_synthetic_scenarios"
            if split == "seed_curated"
            else "- label_source: legacy_converted"
        )
        for field, rate in sorted(payload_split["field_coverage"].items()):
            lines.append(f"- {field}: {rate:.4f}")
        lines.append("")
    lines.extend(coverage.get("comparison_notes", []))
    (args.reports_dir / "label_coverage_summary.md").write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8",
    )
    evaluation = read_json(args.evaluation)
    (args.reports_dir / "error_analysis.md").write_text(
        render_seed_error_analysis(evaluation),
        encoding="utf-8",
    )
    diagnostics = [
        item
        for item in evaluation.get("critical_failure_diagnostics", [])
        if isinstance(item, dict)
    ]
    (args.reports_dir / "safety_diagnostics.md").write_text(
        render_diagnostics_markdown(diagnostics),
        encoding="utf-8",
    )
    print(f"Wrote supplemental tables to {args.reports_dir}")


if __name__ == "__main__":
    main()
