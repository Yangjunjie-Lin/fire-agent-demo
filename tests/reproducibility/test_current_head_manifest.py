import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "artifacts/espc_final_repair/manifests/development_manifest.json"


def test_manifest_binds_current_head_and_truthful_dirty_formal_state():
    if not MANIFEST.is_file():
        __import__("pytest").skip("manifest is generated after the JUnit run")
    payload = json.loads(MANIFEST.read_text(encoding="utf-8"))
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    assert payload["git_commit_sha"] == head
    assert payload["formal_eligibility"] is False
    assert payload["paper_eligible"] is False
    assert payload["index_fingerprints"]["production"]["dense"]["status"] == "disabled"


def test_manifest_resource_benchmark_and_config_hashes_are_present():
    if not MANIFEST.is_file():
        __import__("pytest").skip("manifest is generated after the JUnit run")
    payload = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert len(payload["resource_fingerprint"]) == 64
    assert len(payload["benchmark_split_hash"]) == 64
    assert payload["config_fingerprints"]
