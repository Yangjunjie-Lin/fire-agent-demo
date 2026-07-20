import json

from fire_agent_demo.runtime.stages.context.evidence.knowledge.evidence_retriever import (
    inspect_jsonl_candidate,
    select_usable_jsonl_candidate,
)
from fire_agent_demo.control_planes.resource_admin.resource_health import (
    build_resource_health_report,
)
from fire_agent_demo.shared.resources.loader import load_resource_bundle


def test_empty_candidate_falls_through_and_records_reason(tmp_path):
    (tmp_path / "empty.jsonl").write_text("", encoding="utf-8")
    (tmp_path / "valid.jsonl").write_text('{"chunk_id":"CHK_1","text":"ok"}\n', encoding="utf-8")
    selected, skipped = select_usable_jsonl_candidate(tmp_path, ("empty.jsonl", "valid.jsonl"))
    assert selected == tmp_path / "valid.jsonl"
    assert skipped[0]["reason"] == "empty_file"


def test_corrupt_candidate_is_never_partially_accepted(tmp_path):
    path = tmp_path / "broken.jsonl"
    path.write_text('{"id":"one"}\nnot-json\n', encoding="utf-8")
    result = inspect_jsonl_candidate(path)
    assert result["usable"] is False
    assert result["record_count"] == 1
    assert result["reason"].startswith("json_error")


def test_non_object_jsonl_is_rejected(tmp_path):
    path = tmp_path / "array.jsonl"
    path.write_text('[1,2,3]\n', encoding="utf-8")
    assert inspect_jsonl_candidate(path)["reason"].startswith("record_not_object")


def test_development_health_is_explicitly_not_paper_eligible():
    bundle = load_resource_bundle("configs/resources/default_v1.yaml", validate=True)
    report = build_resource_health_report(bundle)
    assert report["healthy_for_development"] is True
    assert report["paper_eligible"] is False
    assert report["counts"]["evidence_chunk_count"] > 0
    assert any("paper_eligible=false" in warning for warning in report["warnings"])


def test_fingerprint_mismatch_blocks_health():
    bundle = load_resource_bundle("configs/resources/default_v1.yaml", validate=True)
    report = build_resource_health_report(bundle, expected_bundle_fingerprint="wrong")
    assert report["fingerprint_matches"] is False
    assert report["healthy_for_development"] is False


def test_health_report_roundtrips_json():
    bundle = load_resource_bundle("configs/resources/default_v1.yaml", validate=True)
    report = build_resource_health_report(bundle)
    assert json.loads(json.dumps(report))["schema_version"] == "escp-resource-health-v1"
