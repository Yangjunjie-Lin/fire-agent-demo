import subprocess
from pathlib import Path

from fire_agent_demo.evaluation.escp.integration_lineage import (
    integration_lineage_sha256,
    load_integration_lineage,
    validate_integration_lineage,
)


ROOT = Path(__file__).resolve().parents[2]
LINEAGE = ROOT / "configs/escp/integration_lineage_v1.json"


def _patch_id(commit: str) -> str:
    show = subprocess.Popen(
        ["git", "show", commit],
        cwd=ROOT,
        stdout=subprocess.PIPE,
    )
    result = subprocess.run(
        ["git", "patch-id", "--stable"],
        cwd=ROOT,
        stdin=show.stdout,
        capture_output=True,
        text=True,
        check=True,
    )
    assert show.stdout is not None
    show.stdout.close()
    assert show.wait() == 0
    return result.stdout.split()[0]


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


def test_recorded_patch_equivalent_commits_match_actual_history():
    payload = load_integration_lineage(LINEAGE)
    for pair in payload["patch_equivalent_develop_commits"]:
        assert _patch_id(pair["completion_commit"]) == _patch_id(pair["develop_commit"])


def test_full_lineage_commits_exist_in_local_object_database():
    payload = load_integration_lineage(LINEAGE)
    for field in (
        "integration_base_sha",
        "completion_source_sha",
        "completion_only_delta_commit",
    ):
        subprocess.run(
            ["git", "cat-file", "-e", f"{payload[field]}^{{commit}}"],
            cwd=ROOT,
            check=True,
        )
