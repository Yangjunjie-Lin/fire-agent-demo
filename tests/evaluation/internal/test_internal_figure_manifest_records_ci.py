from tests.evaluation.internal.plot_test_utils import render_internal_ci_fixture


def test_internal_figure_manifest_records_ci(tmp_path):
    manifest, _ = render_internal_ci_fixture(tmp_path)
    ci_records = [item for item in manifest["figures"] if item["ci_rendered"]]
    assert ci_records
    assert manifest["ci_rendered_figure_count"] == len(ci_records)
    assert all(item["ci_low_column"].endswith("_ci_low") for item in ci_records)
    assert all(item["ci_high_column"].endswith("_ci_high") for item in ci_records)
    assert all(item["insufficient_power"] is True for item in ci_records)
