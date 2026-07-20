from fire_agent_demo.shared.evaluation_contracts import load_bundle
from scripts.evaluation.internal.export_frozen_predictions import export_frozen_predictions
from tests.evaluation.internal.provenance_test_utils import build_run_manifest


def test_live_bundle_reproducibility_is_complete(tmp_path):
    target = export_frozen_predictions(
        run_manifest=build_run_manifest(tmp_path), output=tmp_path, bundle_id="complete"
    )
    assert load_bundle(target)["reproducibility_complete"] is True
