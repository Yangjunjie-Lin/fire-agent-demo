import pytest
from scripts.evaluation.research.integrity import freeze_hashes


def test_preregistration_hash_frozen(tmp_path):
    source = tmp_path / "prereg.md"; source.write_text("v1", encoding="utf-8")
    manifest = tmp_path / "freeze.json"; freeze_hashes({str(source): source}, manifest)
    source.write_text("v2", encoding="utf-8")
    with pytest.raises(ValueError, match="new version"):
        freeze_hashes({str(source): source}, manifest)
