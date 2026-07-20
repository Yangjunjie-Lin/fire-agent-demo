import hashlib
import xml.etree.ElementTree as ET

from fire_agent_demo.control_planes.evaluation.escp.manifest import parse_junit


def _junit(path, sha):
    root = ET.Element("testsuites")
    suite = ET.SubElement(root, "testsuite", tests="3", failures="0", errors="0", skipped="1", time="1.25")
    properties = ET.SubElement(suite, "properties")
    ET.SubElement(properties, "property", name="git_commit_sha", value=sha)
    ET.SubElement(properties, "property", name="paid_api_calls", value="0")
    ET.SubElement(properties, "property", name="real_world_execution_allowed", value="false")
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def test_junit_traceability_is_parsed_from_runtime_path(tmp_path):
    sha = "a" * 40
    path = tmp_path / "junit.xml"
    _junit(path, sha)
    parsed = parse_junit(path)
    assert parsed["properties"]["git_commit_sha"] == sha
    assert parsed["total"] == 3 and parsed["skipped"] == 1
    assert parsed["artifact_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
