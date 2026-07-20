from scripts.evaluation.external.deepeval.plotting.plot_external_results import plot_capability_results
from tests.evaluation.external.research_test_utils import write_plot_tables


def test_multiple_efforts_only_show_observed_values(tmp_path):
    manifest = plot_capability_results(write_plot_tables(tmp_path / "tables", ("low", "high")))
    assert manifest["reasoning_effort_trend_generated"] is True
    assert manifest["observed_reasoning_efforts"] == ["low", "high"]
