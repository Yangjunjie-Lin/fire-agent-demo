from tests.evaluation.external.plot_test_utils import render_external_ci_fixture


def test_external_figure_manifest_records_ci(tmp_path):
    manifest, _ = render_external_ci_fixture(tmp_path)
    ci_records = [item for item in manifest["figures"] if item["ci_rendered"]]
    assert ci_records
    assert manifest["ci_rendered_figure_count"] == len(ci_records)
    assert all(item["confidence_interval_method"] == "bootstrap_percentile_95" for item in ci_records)
    assert all(item["insufficient_power"] is True for item in ci_records)
