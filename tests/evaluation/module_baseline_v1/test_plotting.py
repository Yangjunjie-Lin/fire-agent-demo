from __future__ import annotations

from fire_agent_demo.control_planes.evaluation.module_baseline_v1.plotting import (
    generate_charts,
)


def test_all_chart_formats_and_source_csv_are_written(tmp_path) -> None:
    chart_dir = tmp_path / "charts"
    tables_dir = tmp_path / "tables"
    names = generate_charts(
        systems=[
            {
                "system_name": "not_run",
                "ranking_status": "NOT_ASSESSED",
                "common_output_score": None,
                "common_rag_score": None,
                "structured_decision_correctness": None,
                "deterministic_safety_score": None,
                "hitl_correctness": None,
                "dynamic_assurance_score": None,
                "universal_total_score": None,
                "rag_total_score": None,
                "full_capability_score": None,
            }
        ],
        per_case=[],
        deltas=[],
        gains=[],
        chart_dir=chart_dir,
        tables_dir=tables_dir,
    )
    assert len(names) == 11
    for name in names:
        assert (chart_dir / f"{name}.png").is_file()
        assert (chart_dir / f"{name}.svg").is_file()
        assert (tables_dir / f"{name}_source.csv").is_file()
