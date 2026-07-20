import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from fire_agent_demo.control_planes.evaluation.escp.manifest import build_manifest, validate_manifest_traceability


ROOT = Path(__file__).resolve().parents[2]
GITHUB_CONTEXT_ENV = (
    "GITHUB_EVENT_NAME",
    "GITHUB_HEAD_REF",
    "GITHUB_BASE_REF",
    "GITHUB_HEAD_SHA",
    "GITHUB_BASE_SHA",
)


@pytest.fixture(autouse=True)
def isolate_github_context(monkeypatch):
    for name in GITHUB_CONTEXT_ENV:
        monkeypatch.delenv(name, raising=False)


def make_junit(path, source, metadata=None):
    root = ET.Element("testsuites")
    suite = ET.SubElement(root, "testsuite", tests="1", failures="0", errors="0", skipped="0", time="0")
    props = ET.SubElement(suite, "properties")
    ET.SubElement(props, "property", name="git_commit_sha", value=source)
    ET.SubElement(props, "property", name="paid_api_calls", value="0")
    ET.SubElement(props, "property", name="real_world_execution_allowed", value="false")
    for name, value in (metadata or {}).items():
        ET.SubElement(props, "property", name=name, value=value)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def test_manifest_hash_and_source_match_runtime_junit(tmp_path):
    source = "d" * 40
    junit = tmp_path / "junit.xml"
    make_junit(
        junit,
        source,
        {
            "git_checkout_mode": "workflow_dispatch",
            "git_head_branch_sha": source,
            "git_base_branch_sha": "",
            "github_event_name": "workflow_dispatch",
            "github_head_ref": "",
            "github_base_ref": "",
        },
    )
    manifest, _, _ = build_manifest(root=ROOT, junit_path=junit, source_commit_sha=source, repository_state="clean", test_exit_code=0, ci_run_id="123", ci_run_attempt="2", workflow_name="Python Tests", workflow_event="workflow_dispatch")
    assert validate_manifest_traceability(manifest, junit_path=junit) == []
    assert manifest["ci_run_id"] == "123" and manifest["ci_run_attempt"] == "2"
    assert manifest["tested_commit_sha"] == source


def test_source_mismatch_fails_before_manifest_is_written(tmp_path):
    junit = tmp_path / "junit.xml"
    make_junit(junit, "e" * 40)
    with pytest.raises(ValueError, match="JUnit source commit mismatch"):
        build_manifest(root=ROOT, junit_path=junit, source_commit_sha="f" * 40, repository_state="clean", test_exit_code=0)


def test_dirty_manifest_has_deterministic_worktree_fingerprint(tmp_path):
    source = "d" * 40
    junit = tmp_path / "junit.xml"
    make_junit(junit, source)
    first, _, _ = build_manifest(
        root=ROOT,
        junit_path=junit,
        source_commit_sha=source,
        repository_state="dirty",
        test_exit_code=0,
    )
    second, _, _ = build_manifest(
        root=ROOT,
        junit_path=junit,
        source_commit_sha=source,
        repository_state="dirty",
        test_exit_code=0,
    )
    assert len(first["working_tree_diff_sha256"]) == 64
    assert first["working_tree_diff_sha256"] == second["working_tree_diff_sha256"]
    assert validate_manifest_traceability(first, junit_path=junit) == []
