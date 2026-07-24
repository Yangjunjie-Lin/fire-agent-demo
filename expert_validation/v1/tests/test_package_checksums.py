from __future__ import annotations

import json
from pathlib import Path

from expert_validation.v1.checksum_policy import sha256_file


ROOT = Path(__file__).resolve().parents[1]


def test_frozen_package_checksums_match_tracked_files() -> None:
    manifest = json.loads((ROOT / "checksums.json").read_text(encoding="utf-8"))
    assert manifest["algorithm"] == "sha256"
    assert manifest["files"]
    for relative, expected in manifest["files"].items():
        path = ROOT / relative
        assert path.is_file(), relative
        assert sha256_file(path) == expected, relative
