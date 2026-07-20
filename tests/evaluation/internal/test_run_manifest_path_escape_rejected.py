import json

import pytest

from scripts.evaluation.internal.run_provenance import validate_run_provenance_manifest
from tests.evaluation.internal.provenance_test_utils import build_run_manifest


def test_run_manifest_path_escape_is_rejected(tmp_path):
    manifest = build_run_manifest(tmp_path)
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["predictions_path"] = "../predictions.jsonl"
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="path escape"):
        validate_run_provenance_manifest(manifest)
