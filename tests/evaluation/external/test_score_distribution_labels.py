from scripts.evaluation.external.deepeval.plotting.plot_external_results import plot_capability_results
from tests.evaluation.external.research_test_utils import write_plot_tables


def test_score_distribution_labels(tmp_path):
    manifest = plot_capability_results(write_plot_tables(tmp_path / "tables"))
    names = " ".join(manifest["figure_paths"])
    assert "metric_score_distribution" in names and "case_macro_score_distribution" in names
