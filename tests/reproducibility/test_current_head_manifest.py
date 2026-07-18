import xml.etree.ElementTree as ET
from pathlib import Path

from fire_agent_demo.control_planes.evaluation.escp.manifest import build_manifest


ROOT = Path(__file__).resolve().parents[2]
GITHUB_CONTEXT_ENV = (
    "GITHUB_EVENT_NAME",
    "GITHUB_HEAD_REF",
    "GITHUB_BASE_REF",
    "GITHUB_HEAD_SHA",
    "GITHUB_BASE_SHA",
)


def test_manifest_distinguishes_tested_source_from_generator_runtime(
    tmp_path,
    monkeypatch,
):
    for name in GITHUB_CONTEXT_ENV:
        monkeypatch.delenv(name, raising=False)

    source = "b" * 40
    junit = tmp_path / "junit.xml"
    root = ET.Element("testsuites")
    suite = ET.SubElement(root, "testsuite", tests="1", failures="0", errors="0", skipped="0", time="0.1")
    props = ET.SubElement(suite, "properties")
    ET.SubElement(props, "property", name="git_commit_sha", value=source)
    ET.SubElement(props, "property", name="paid_api_calls", value="0")
    ET.SubElement(props, "property", name="real_world_execution_allowed", value="false")
    ET.ElementTree(root).write(junit, encoding="utf-8", xml_declaration=True)
    manifest, summary, formal = build_manifest(
        root=ROOT, junit_path=junit, source_commit_sha=source,
        repository_state="dirty", test_exit_code=0,
    )
    assert manifest["source_commit_sha"] == source
    assert manifest["tested_commit_sha"] == source
    assert manifest["generator_runtime_sha"] != source
    assert manifest["working_tree_dirty"] is True
    assert summary["passed"] == 1
    assert formal["formal_eligibility"] is False
    assert manifest["index_fingerprints"]["production"]["dense"]["status"] == "disabled"
