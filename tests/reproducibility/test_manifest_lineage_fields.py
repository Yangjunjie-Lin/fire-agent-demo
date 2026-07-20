import xml.etree.ElementTree as ET
from pathlib import Path

from fire_agent_demo.control_planes.evaluation.escp.integration_lineage import (
    integration_lineage_sha256,
    load_integration_lineage,
)
from fire_agent_demo.control_planes.evaluation.escp.manifest import (
    build_manifest,
    validate_manifest_traceability,
)


ROOT = Path(__file__).resolve().parents[2]
LINEAGE = ROOT / "configs/escp/integration_lineage_v1.json"
GITHUB_CONTEXT_ENV = (
    "GITHUB_EVENT_NAME",
    "GITHUB_HEAD_REF",
    "GITHUB_BASE_REF",
    "GITHUB_HEAD_SHA",
    "GITHUB_BASE_SHA",
)


def test_manifest_uses_versioned_historical_lineage_fields(tmp_path, monkeypatch):
    for name in GITHUB_CONTEXT_ENV:
        monkeypatch.delenv(name, raising=False)

    source = "1" * 40
    target = "2" * 40
    junit = tmp_path / "junit.xml"
    root = ET.Element("testsuites")
    suite = ET.SubElement(root, "testsuite", tests="1", failures="0", errors="0", skipped="0", time="0.1")
    properties = ET.SubElement(suite, "properties")
    ET.SubElement(properties, "property", name="git_commit_sha", value=source)
    ET.SubElement(properties, "property", name="paid_api_calls", value="0")
    ET.SubElement(properties, "property", name="real_world_execution_allowed", value="false")
    ET.ElementTree(root).write(junit, encoding="utf-8", xml_declaration=True)
    manifest, _, _ = build_manifest(
        root=ROOT,
        junit_path=junit,
        source_commit_sha=source,
        target_branch_sha=target,
        integration_lineage_path=LINEAGE,
        repository_state="clean",
        test_exit_code=0,
    )
    lineage = load_integration_lineage(LINEAGE)
    assert manifest["tested_commit_sha"] == source
    assert manifest["target_branch_sha_at_run"] == target
    assert manifest["integration_base_sha"] == lineage["integration_base_sha"]
    assert manifest["completion_source_sha"] == lineage["completion_source_sha"]
    assert manifest["integration_lineage_sha256"] == integration_lineage_sha256(LINEAGE)
    assert validate_manifest_traceability(
        manifest,
        junit_path=junit,
        integration_lineage_path=LINEAGE,
        require_clean=True,
    ) == []
