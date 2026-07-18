import xml.etree.ElementTree as ET
from pathlib import Path

from fire_agent_demo.control_planes.evaluation.escp.manifest import (
    build_manifest,
    validate_manifest_traceability,
)


ROOT = Path(__file__).resolve().parents[2]
GITHUB_CONTEXT_ENV = (
    "GITHUB_EVENT_NAME",
    "GITHUB_HEAD_REF",
    "GITHUB_BASE_REF",
    "GITHUB_HEAD_SHA",
    "GITHUB_BASE_SHA",
)


def _clear_github_context(monkeypatch) -> None:
    for name in GITHUB_CONTEXT_ENV:
        monkeypatch.delenv(name, raising=False)


def _write_junit(path: Path, source: str) -> None:
    root = ET.Element("testsuites")
    suite = ET.SubElement(
        root,
        "testsuite",
        tests="1",
        failures="0",
        errors="0",
        skipped="0",
        time="0.1",
    )
    properties = ET.SubElement(suite, "properties")
    values = {
        "git_commit_sha": source,
        "paid_api_calls": "0",
        "real_world_execution_allowed": "false",
        "git_checkout_mode": "branch_head",
        "git_head_branch_sha": source,
        "git_base_branch_sha": "",
        "github_event_name": "push",
        "github_head_ref": "",
        "github_base_ref": "",
    }
    for name, value in values.items():
        ET.SubElement(properties, "property", name=name, value=value)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def test_branch_head_sha_equals_tested_commit(tmp_path, monkeypatch):
    _clear_github_context(monkeypatch)
    source = "d" * 40
    junit = tmp_path / "junit.xml"
    _write_junit(junit, source)
    manifest, _, _ = build_manifest(
        root=ROOT,
        junit_path=junit,
        source_commit_sha=source,
        checkout_commit_sha=source,
        head_branch_sha=source,
        target_branch_sha=source,
        checkout_mode="branch_head",
        workflow_event="push",
        repository_state="clean",
        test_exit_code=0,
    )
    assert manifest["head_branch_sha"] == manifest["tested_commit_sha"]
    assert validate_manifest_traceability(manifest, junit_path=junit) == []


def test_branch_head_validator_rejects_distinct_head_sha(tmp_path, monkeypatch):
    _clear_github_context(monkeypatch)
    source = "d" * 40
    junit = tmp_path / "junit.xml"
    _write_junit(junit, source)
    manifest, _, _ = build_manifest(
        root=ROOT,
        junit_path=junit,
        source_commit_sha=source,
        checkout_commit_sha=source,
        head_branch_sha=source,
        target_branch_sha=source,
        checkout_mode="branch_head",
        workflow_event="push",
        repository_state="clean",
        test_exit_code=0,
    )
    manifest["head_branch_sha"] = "e" * 40
    assert "branch_head_sha_mismatch" in validate_manifest_traceability(
        manifest, junit_path=junit
    )
