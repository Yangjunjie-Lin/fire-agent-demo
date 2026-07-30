from scripts.evaluation.external.deepeval.plotting.plot_external_results import plot_capability_results
from tests.evaluation.external.research_test_utils import write_plot_tables


def test_empty_calibration_plot_not_generated(tmp_path):
    manifest = plot_capability_results(write_plot_tables(tmp_path / "tables"))
    assert manifest["calibration_plot_generated"] is False
    assert not any("human_calibration" in path for path in manifest["figure_paths"])
