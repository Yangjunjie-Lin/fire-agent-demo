from pathlib import Path

from fire_agent_demo.control_planes.evaluation.escp.integration_lineage import (
    integration_lineage_sha256,
    load_integration_lineage,
    validate_integration_lineage,
)


ROOT = Path(__file__).resolve().parents[2]
LINEAGE = ROOT / "configs/escp/integration_lineage_v1.json"
EXPECTED_PATCH_EQUIVALENT_COMMITS = [
    {"completion_commit": "a8e4609", "develop_commit": "8cb7138"},
    {"completion_commit": "b9d8a92", "develop_commit": "c92fa04"},
    {"completion_commit": "4ffce8d", "develop_commit": "9797503"},
]


def test_versioned_lineage_is_valid_and_hashable_without_remote_lookup():
    payload = load_integration_lineage(LINEAGE)
    assert validate_integration_lineage(payload) == []
    assert len(integration_lineage_sha256(LINEAGE)) == 64
    assert payload["historical_record"] is True


def test_lineage_hash_is_stable_across_checkout_line_endings(tmp_path):
    payload = LINEAGE.read_text(encoding="utf-8")
    lf = tmp_path / "lineage_lf.json"
    crlf = tmp_path / "lineage_crlf.json"
    lf.write_bytes(payload.replace("\r\n", "\n").encode("utf-8"))
    crlf.write_bytes(payload.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8"))
    assert integration_lineage_sha256(lf) == integration_lineage_sha256(crlf)


def test_recorded_patch_equivalent_mapping_is_stable():
    payload = load_integration_lineage(LINEAGE)
    assert payload["patch_equivalent_develop_commits"] == (
        EXPECTED_PATCH_EQUIVALENT_COMMITS
    )


def test_historical_lineage_does_not_require_git_object_database_access():
    payload = load_integration_lineage(LINEAGE)
    assert validate_integration_lineage(payload) == []
    source = (
        ROOT
        / "src/fire_agent_demo/control_planes/evaluation/escp/integration_lineage.py"
    ).read_text(encoding="utf-8")
    assert "subprocess" not in source
    assert "git cat-file" not in source
    assert "git patch-id" not in source
