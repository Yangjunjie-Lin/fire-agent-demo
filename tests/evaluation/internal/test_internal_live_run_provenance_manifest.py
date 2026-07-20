from scripts.evaluation.internal.run_provenance import (
    RUN_PROVENANCE_SCHEMA,
    validate_run_provenance_manifest,
)
from tests.evaluation.internal.provenance_test_utils import build_run_manifest


def test_internal_live_run_manifest_verifies_real_assets(tmp_path):
    payload = validate_run_provenance_manifest(build_run_manifest(tmp_path))
    assert payload["schema_version"] == RUN_PROVENANCE_SCHEMA
    assert payload["resource_bundle_status"] == "present"
    assert payload["working_tree_clean"] is True
    assert len(payload["_resolved_paths"]) == 7
