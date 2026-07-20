from scripts.evaluation.research.integrity import freeze_hashes, validate_frozen_hashes


def test_rubric_hash_frozen(tmp_path):
    rubric = tmp_path / "rubric.txt"; rubric.write_text("threshold=0.7", encoding="utf-8")
    manifest = tmp_path / "freeze.json"; freeze_hashes({str(rubric): rubric}, manifest)
    rubric.write_text("threshold=0.6", encoding="utf-8")
    assert validate_frozen_hashes(manifest)["valid"] is False
