from __future__ import annotations

from fire_agent_demo.evaluation.fireagent_bench.reporting.paper_report import (
    build_paper_style_report,
)


def test_paper_style_report_contains_limitations():
    text = build_paper_style_report()
    assert "Current limitations" in text
    assert "not independently expert-labeled" in text
    assert "Real-world emergency deployment validation remains out of scope" in text
    assert "deployment-ready" not in text.lower()
    assert "fully validated" not in text.lower()
