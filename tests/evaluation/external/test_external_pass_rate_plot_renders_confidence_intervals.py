from tests.evaluation.external.plot_test_utils import render_external_ci_fixture


def test_external_pass_rate_plot_renders_confidence_intervals(tmp_path):
    manifest, _ = render_external_ci_fixture(tmp_path)
    records = [item for item in manifest["figures"] if "pass_rate_by_effort" in item["figure_path"]]
    assert records
    assert all(item["ci_rendered"] is True for item in records)
    assert all(item["ci_low_column"] == "judge_pass_rate_ci_low" for item in records)
