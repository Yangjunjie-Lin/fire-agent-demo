from __future__ import annotations

from fire_agent_demo.evaluation.fireagent_bench.paper_report import (
    build_paper_style_report,
)


def test_paper_style_report_contains_limitations():
    text = build_paper_style_report()
    assert "Limitations" in text
    assert "not equivalent to independently expert-labeled" in text
    assert "does not validate real-world emergency deployment" in text
    assert "deployment-ready" not in text.lower()
    assert "fully validated" not in text.lower()
