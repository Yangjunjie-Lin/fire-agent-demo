import pytest

from scripts.evaluation.internal.export_frozen_predictions import export_frozen_predictions
from tests.evaluation.internal.provenance_test_utils import build_run_manifest


def test_development_bundle_requires_effective_runtime_config(tmp_path):
    manifest = build_run_manifest(tmp_path)
    (tmp_path / "effective_runtime_config.json").unlink()
    with pytest.raises(FileNotFoundError, match="effective_runtime_config_path"):
        export_frozen_predictions(run_manifest=manifest, output=tmp_path)
