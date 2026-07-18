import xml.etree.ElementTree as ET
from pathlib import Path

from fire_agent_demo.control_planes.evaluation.escp.manifest import (
    build_manifest,
    validate_manifest_traceability,
)


ROOT = Path(__file__).resolve().parents[2]


def _write_junit(path: Path, *, tested: str, head: str, base: str) -> None:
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
        "git_commit_sha": tested,
        "paid_api_calls": "0",
        "real_world_execution_allowed": "false",
        "git_checkout_mode": "pull_request_merge",
        "git_head_branch_sha": head,
        "git_base_branch_sha": base,
        "github_event_name": "pull_request",
        "github_head_ref": "codex/escp-completion-integration",
        "github_base_ref": "develop",
    }
    for name, value in values.items():
        ET.SubElement(properties, "property", name=name, value=value)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def test_pr_merge_checkout_keeps_tested_head_and_base_semantics_distinct(tmp_path):
    tested = "a" * 40
    head = "b" * 40
    base = "c" * 40
    junit = tmp_path / "junit.xml"
    _write_junit(junit, tested=tested, head=head, base=base)
    manifest, _, _ = build_manifest(
        root=ROOT,
        junit_path=junit,
        source_commit_sha=tested,
        checkout_commit_sha=tested,
        head_branch_sha=head,
        base_branch_sha=base,
        target_branch_sha=base,
        checkout_mode="pull_request_merge",
        github_head_ref="codex/escp-completion-integration",
        github_base_ref="develop",
        workflow_event="pull_request",
        repository_state="clean",
        test_exit_code=0,
    )
    assert manifest["tested_commit_sha"] == tested
    assert manifest["checkout_commit_sha"] == tested
    assert manifest["head_branch_sha"] == head
    assert manifest["base_branch_sha"] == base
    assert manifest["target_branch_sha_at_run"] == base
    assert head != tested
    assert validate_manifest_traceability(manifest, junit_path=junit) == []


def test_pr_target_must_equal_base(tmp_path):
    tested = "a" * 40
    head = "b" * 40
    base = "c" * 40
    junit = tmp_path / "junit.xml"
    _write_junit(junit, tested=tested, head=head, base=base)
    manifest, _, _ = build_manifest(
        root=ROOT,
        junit_path=junit,
        source_commit_sha=tested,
        checkout_commit_sha=tested,
        head_branch_sha=head,
        base_branch_sha=base,
        target_branch_sha=base,
        checkout_mode="pull_request_merge",
        github_head_ref="codex/escp-completion-integration",
        github_base_ref="develop",
        workflow_event="pull_request",
        repository_state="clean",
        test_exit_code=0,
    )
    manifest["target_branch_sha_at_run"] = "d" * 40
    assert "pull_request_target_base_mismatch" in validate_manifest_traceability(
        manifest, junit_path=junit
    )
