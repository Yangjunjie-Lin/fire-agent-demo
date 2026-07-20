import json

import pytest

from scripts.evaluation.internal.run_provenance import validate_run_provenance_manifest
from tests.evaluation.internal.provenance_test_utils import build_run_manifest


def test_run_manifest_sha_mismatch_is_rejected(tmp_path):
    manifest = build_run_manifest(tmp_path)
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["predictions_sha256"] = "f" * 64
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="SHA mismatch"):
        validate_run_provenance_manifest(manifest)
