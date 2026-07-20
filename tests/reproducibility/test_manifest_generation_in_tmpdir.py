import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/evaluation/escp/generate_manifest.py"
GITHUB_CONTEXT_ENV = (
    "GITHUB_EVENT_NAME",
    "GITHUB_HEAD_REF",
    "GITHUB_BASE_REF",
    "GITHUB_HEAD_SHA",
    "GITHUB_BASE_SHA",
    "GITHUB_SHA",
)


def test_manifest_cli_generates_only_runtime_paths_and_explicit_source(tmp_path):
    source = "c" * 40
    junit = tmp_path / "junit.xml"
    root = ET.Element("testsuites")
    suite = ET.SubElement(root, "testsuite", tests="2", failures="0", errors="0", skipped="0", time="0.2")
    props = ET.SubElement(suite, "properties")
    ET.SubElement(props, "property", name="git_commit_sha", value=source)
    ET.SubElement(props, "property", name="paid_api_calls", value="0")
    ET.SubElement(props, "property", name="real_world_execution_allowed", value="false")
    ET.ElementTree(root).write(junit, encoding="utf-8", xml_declaration=True)
    manifest = tmp_path / "development_manifest.json"
    summary = tmp_path / "test_summary.json"
    digest = tmp_path / "test_artifact.sha256"
    formal = tmp_path / "formal_readiness_report.json"
    env = os.environ.copy()
    for name in GITHUB_CONTEXT_ENV:
        env.pop(name, None)
    result = subprocess.run([
        sys.executable, str(SCRIPT), "--junit", str(junit),
        "--source-commit", source, "--target-branch-sha", source,
        "--repository-state", "clean",
        "--output", str(manifest), "--summary-output", str(summary),
        "--hash-output", str(digest), "--formal-output", str(formal),
    ], cwd=ROOT, capture_output=True, text=True, env=env)
    assert result.returncode == 0, result.stderr
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    assert payload["source_commit_sha"] == source
    assert payload["tested_commit_sha"] == source
    assert payload["artifact_generated_after_checkout"] is True
    assert payload["working_tree_dirty"] is False
    assert not any(
        Path(path).name
        in {
            "test_summary.json",
            "test_artifact.sha256",
            "current_readiness.json",
            "current_readiness.md",
        }
        for path in payload["artifact_hashes"]
    )
    assert json.loads(summary.read_text(encoding="utf-8"))["source_commit_sha"] == source
    assert json.loads(formal.read_text(encoding="utf-8"))["formal_eligibility"] is False
