from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from fire_agent_demo.control_planes.evaluation.assurance_literature_v1.orchestrator import run_comparison


ROOT = Path(__file__).resolve().parents[3]
EXTERNAL = ROOT.parent / "fire-external-baseline-reproduction"


def test_offline_comparison_emits_conditional_nonranking_artifact(tmp_path):
    external_src = EXTERNAL / "src"
    external_runner = external_src / "external_baselines/assurance_literature/runner.py"
    if not external_runner.is_file():
        pytest.skip("optional external assurance-literature checkout is unavailable")
    if str(external_src) not in sys.path:
        sys.path.insert(0, str(external_src))
    from external_baselines.assurance_literature.runner import run_suite

    external_run = run_suite(
        dataset=EXTERNAL / "tests/fixtures/assurance_literature/toy_cases.json",
        output_root=tmp_path / "external",
        run_id="external-toy",
        limit=10,
    )
    run_dir = run_comparison(
        repo_root=ROOT,
        external_repo=EXTERNAL,
        config_path=ROOT / "configs/evaluation/assurance_literature_comparison_v1.yaml",
        output_root=tmp_path / "main",
        run_id="main-toy",
        external_run=external_run,
    )
    manifest = json.loads((run_dir / "run_manifest.json").read_text(encoding="utf-8"))
    scores = json.loads((run_dir / "overall_scores.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "CONDITIONAL_PASS"
    assert manifest["comparison_valid"] is False
    assert len(scores) == 9
    assert all(row["rank"] is None for row in scores)
    assert all(row["eligibility"] == "NOT_ELIGIBLE_FORMAL_RANKING" for row in scores)
    assert (run_dir / "charts/capability_coverage_heatmap.png").is_file()
    assert (run_dir / "charts/capability_coverage_heatmap.svg").is_file()
    assert (run_dir / "reports/comparison_report_zh-CN.md").is_file()
