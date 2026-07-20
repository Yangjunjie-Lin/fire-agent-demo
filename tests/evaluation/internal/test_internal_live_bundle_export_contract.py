from fire_agent_demo.shared.evaluation_contracts import load_bundle
from scripts.evaluation.contracts.validate_frozen_prediction_bundle import validate_for_usage
from scripts.evaluation.internal.export_frozen_predictions import export_frozen_predictions
from tests.evaluation.internal.provenance_test_utils import build_run_manifest


def test_run_manifest_exports_valid_development_bundle(tmp_path):
    target = export_frozen_predictions(
        run_manifest=build_run_manifest(tmp_path),
        output=tmp_path,
        bundle_id="development_contract",
        execution_class="development",
    )
    payload = load_bundle(target)
    report = validate_for_usage(bundle=target, usage="development")
    assert payload["execution_class"] == "development"
    assert payload["placeholder_fields"] == []
    assert payload["reproducibility_complete"] is True
    assert payload["real_world_execution_allowed"] is False
    assert payload["allow_persist"] is False
    assert report["valid"] is True
