import pandas as pd

from tests.evaluation.internal.plot_test_utils import render_internal_ci_fixture


def test_internal_plot_does_not_render_na_as_zero(tmp_path):
    manifest, summary_path = render_internal_ci_fixture(tmp_path)
    summary = pd.read_csv(summary_path)
    unsupported = summary[summary["variant_status"] == "not_applicable"]
    assert unsupported["action_set_exact_match_accuracy"].isna().all()
    assert manifest["na_rendered_as_zero"] is False
    assert manifest["unsupported_variants_rendered_as_zero"] is False
