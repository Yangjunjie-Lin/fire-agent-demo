from fire_agent_demo.control_planes.resource_admin.services.experiment_service import ExperimentService
from fire_agent_demo.control_planes.resource_admin.indexing.experiment_indexer import ExperimentIndexer
import json


def test_manifest_backed_experiment_lineage(mini_control_plane):
    result = ExperimentService(mini_control_plane["database"]).lineage("run_1")
    assert result["experiments"][0]["bundle_id"] == "mini_bundle_v1"
    assert any(item["relation_type"] == "USES_BUNDLE" for item in result["relations"])


def test_formal_development_unknown_and_bundle_issues_are_truthful(tmp_path):
    root = tmp_path / "outputs/resource_experiments"
    manifests = [
        {"run_id": "formal", "execution_class": "formal", "experiment_formal_eligible": True, "bundle_id": "known", "resource_bundle_sha256": "a" * 64},
        {"run_id": "dev", "execution_class": "development", "bundle_id": "known", "resource_bundle_sha256": "a" * 64},
        {"run_id": "unknown", "bundle_id": "missing", "resource_bundle_sha256": "b" * 64},
    ]
    for payload in manifests:
        path = root / payload["run_id"] / "experiment_manifest.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(payload), encoding="utf-8")
    _, records, _, issues = ExperimentIndexer(tmp_path).index([root], {"known": "a" * 64})
    classes = {item["run_id"]: item["execution_class"] for item in records}
    assert classes == {"dev": "development", "formal": "formal", "unknown": "unknown"}
    types = {item.issue_type for item in issues}
    assert "experiment_unknown_bundle_id" in types
    assert "experiment_unknown_bundle_sha" in types
