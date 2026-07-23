from scripts.evaluation.external.deepeval.plotting.plot_external_results import (
    plot_capability_results,
)
from tests.evaluation.external.research_test_utils import write_plot_tables


def test_external_pass_rate_plot_renders_confidence_intervals(tmp_path):
    tables = write_plot_tables(tmp_path / "tables", ("low", "high"))
    manifest = plot_capability_results(tables)
    records = [item for item in manifest["figures"] if "pass_rate_by_effort" in item["figure_path"]]
    assert records
    assert all(item["ci_rendered"] is True for item in records)
    assert all(item["ci_low_column"] == "case_macro_judge_pass_rate_ci_low" for item in records)
