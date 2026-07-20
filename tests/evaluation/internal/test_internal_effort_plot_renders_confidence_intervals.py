from tests.evaluation.internal.plot_test_utils import render_internal_ci_fixture


def test_internal_effort_plot_renders_confidence_intervals(tmp_path):
    manifest, _ = render_internal_ci_fixture(tmp_path)
    records = [
        item
        for item in manifest["figures"]
        if "action_accuracy_by_effort" in item["figure_path"]
    ]
    assert records
    assert all(item["ci_rendered"] is True for item in records)
    assert all(item["ci_point_count"] == 1 for item in records)
