from scripts.evaluation.external.deepeval.plotting.plot_external_results import plot_capability_results
from tests.evaluation.external.research_test_utils import write_plot_tables


def test_one_effort_does_not_create_trend_plot(tmp_path):
    manifest = plot_capability_results(write_plot_tables(tmp_path / "tables"))
    assert manifest["reasoning_effort_trend_generated"] is False
    assert not any("by_effort" in path for path in manifest["figure_paths"])
