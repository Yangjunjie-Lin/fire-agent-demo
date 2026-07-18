from __future__ import annotations

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import (
    PAPER_STYLE_REPORT,
)


def test_paper_style_report_contains_limitations():
    """Validate the committed paper-facing report on a clean checkout.

    The report builder consumes regenerable evaluation outputs under ``outputs/``.
    Those large runtime artifacts are intentionally gitignored, so this contract
    test must not require them to exist in CI.
    """

    assert PAPER_STYLE_REPORT.is_file()
    text = PAPER_STYLE_REPORT.read_text(encoding="utf-8")
    assert "Current limitations" in text
    assert "not independently expert-labeled" in text
    assert "Real-world emergency deployment validation remains out of scope" in text
    assert "deployment-ready" not in text.lower()
    assert "fully validated" not in text.lower()
