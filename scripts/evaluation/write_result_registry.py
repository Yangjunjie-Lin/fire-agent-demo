#!/usr/bin/env python3
"""Write result registry and paper manifest from current evaluation outputs."""

from __future__ import annotations

import argparse
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "src"))

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import (  # noqa: E402
    PAPER_ARTIFACT_MANIFEST,
    PAPER_MANIFESTS_DIR,
    PAPER_REPORTS_DIR,
    PAPER_STYLE_REPORT,
    SEED_CURATED_CASES,
    SEED_CURATED_EVAL,
    TEST_PUBLIC_CASES,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.reporting.result_registry import (  # noqa: E402
    build_result_registry,
    git_head,
    sha256_file,
    update_summary_file,
    write_result_registry,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.scoring.metrics import (  # noqa: E402
    FIREAGENT_BENCH_METRIC_VERSION,
)
from fire_agent_demo.control_planes.evaluation.freeze.path_roots import (  # noqa: E402
    add_path_root_arguments,
    remap_under_root,
    resolve_artifact_root,
    resolve_output_root,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO_ROOT / "outputs/fireagent_bench_v1/result_registry.json",
    )
    add_path_root_arguments(parser)
    args = parser.parse_args()
    output_root = resolve_output_root(args.output_root)
    artifact_root = resolve_artifact_root(args.artifact_root)
    args.output = remap_under_root(
        args.output,
        kind="output",
        output_root=output_root,
        artifact_root=artifact_root,
        repo_root=REPO_ROOT,
    )
    manifest_path = remap_under_root(
        PAPER_ARTIFACT_MANIFEST,
        kind="artifact",
        output_root=output_root,
        artifact_root=artifact_root,
        repo_root=REPO_ROOT,
    )
    manifests_dir = remap_under_root(
        PAPER_MANIFESTS_DIR,
        kind="artifact",
        output_root=output_root,
        artifact_root=artifact_root,
        repo_root=REPO_ROOT,
    )
    paper_style = remap_under_root(
        PAPER_STYLE_REPORT,
        kind="artifact",
        output_root=output_root,
        artifact_root=artifact_root,
        repo_root=REPO_ROOT,
    )

    registry_path = write_result_registry(
        args.output,
        mirror_path=manifests_dir / "experiment_results.json",
    )
    registry = build_result_registry()
    update_summary_file(
        registry,
        summary_path=remap_under_root(
            PAPER_REPORTS_DIR / "fireagent_bench_summary.md",
            kind="artifact",
            output_root=output_root,
            artifact_root=artifact_root,
            repo_root=REPO_ROOT,
        ),
    )

    config_path = REPO_ROOT / "configs/experiments/paper_v1.yaml"
    corpus_manifest = remap_under_root(
        REPO_ROOT / "artifacts/firebench_interop_v1/runner_seed_curated/corpus_manifest.json",
        kind="artifact",
        output_root=output_root,
        artifact_root=artifact_root,
        repo_root=REPO_ROOT,
    )
    public_eval = remap_under_root(
        REPO_ROOT / "outputs/fireagent_bench_v1/test_public/full_system_mock.json",
        kind="output",
        output_root=output_root,
        artifact_root=artifact_root,
        repo_root=REPO_ROOT,
    )
    seed_eval = remap_under_root(
        SEED_CURATED_EVAL,
        kind="output",
        output_root=output_root,
        artifact_root=artifact_root,
        repo_root=REPO_ROOT,
    )
    manifest = {
        "schema": "paper_artifact_manifest_v1",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "commit_sha": git_head(),
        "git_dirty": registry.get("git_dirty"),
        "branch": registry.get("branch"),
        "dataset_sha": sha256_file(SEED_CURATED_CASES),
        "split_sha": {
            "seed_curated": sha256_file(SEED_CURATED_CASES),
            "test_public": sha256_file(TEST_PUBLIC_CASES),
        },
        "corpus_manifest_sha": sha256_file(corpus_manifest),
        "config_sha": sha256_file(config_path),
        "schema_sha": {
            "case": sha256_file(REPO_ROOT / "schemas/fireagent_bench_v1/case.schema.json"),
            "prediction": sha256_file(
                REPO_ROOT / "schemas/fireagent_bench_v1/prediction.schema.json"
            ),
        },
        "metric_version": FIREAGENT_BENCH_METRIC_VERSION,
        "method": "full_system",
        "model": "mock_offline",
        "protocol": "independent_execution_mock",
        "formal_eligible": False,
        "source_result_file_sha": {
            "seed_curated": sha256_file(seed_eval),
            "test_public": sha256_file(public_eval),
            "result_registry": sha256_file(registry_path),
        },
        "generated_report_sha": {"paper_style_report": sha256_file(paper_style)},
        "paid_api_used": False,
        "real_world_execution_allowed": False,
        "environment": {"python": sys.version.split()[0], "platform": platform.platform()},
        "notes": [
            "mock results are engineering-only; formal_result=false",
            "seed_curated is synthetic_template_based/single_curator/not_expert_adjudicated",
        ],
    }
    manifests_dir.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {registry_path}")
    print(f"wrote {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
