import hashlib
import json
import shutil

import pytest

from fire_agent_demo.control_planes.resource_admin.services.review_service import ReviewService


def service(root, *, write_allowed=False):
    return ReviewService(root, allowed_review_queue_paths=("data/processed/static_update/review_queue.jsonl",), write_allowed=write_allowed)


def test_review_defaults_to_dry_run(mini_control_plane):
    path = mini_control_plane["review"]
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    result = service(mini_control_plane["root"]).decide(path, candidate_id="CAND_1", decision="approved", reviewer="Tester")
    assert result["dry_run"] is True
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before


def test_applied_review_is_backed_up_atomic_and_audited(mini_control_plane, tmp_path):
    queue = tmp_path / "data/processed/static_update/review_queue.jsonl"
    queue.parent.mkdir(parents=True)
    shutil.copy2(mini_control_plane["review"], queue)
    processed = tmp_path / "data/processed/4A_cag_rules/stable_rules.jsonl"
    processed.parent.mkdir(parents=True)
    shutil.copy2(mini_control_plane["root"] / "data/processed/4A_cag_rules/stable_rules.jsonl", processed)
    formal_bundle = tmp_path / "configs/resources/mini.yaml"
    formal_bundle.parent.mkdir(parents=True)
    shutil.copy2(mini_control_plane["bundle"], formal_bundle)
    protected_before = {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in (processed, formal_bundle)}
    result = service(tmp_path, write_allowed=True).decide(queue, candidate_id="CAND_1", decision="approved", reviewer="Tester", notes="verified", apply=True)
    record = json.loads(queue.read_text(encoding="utf-8").splitlines()[0])
    assert result["dry_run"] is False
    assert record["status"] == "approved" and record["approved_for_ingestion"] is True
    assert list((tmp_path / "outputs/resource_admin/backups").glob("*.jsonl"))
    assert (tmp_path / "outputs/resource_admin/audit/review_actions.jsonl").is_file()
    assert result["processed_assets_modified"] is False and result["kg_rebuilt"] is False
    assert protected_before == {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in protected_before}


def test_write_disabled_by_config_rejects_apply_but_allows_dry_run(mini_control_plane):
    review = service(mini_control_plane["root"])
    assert review.decide(mini_control_plane["review"], candidate_id="CAND_1", decision="approved", reviewer="Tester")["dry_run"] is True
    with pytest.raises(PermissionError, match="writes are disabled"):
        review.decide(mini_control_plane["review"], candidate_id="CAND_1", decision="approved", reviewer="Tester", apply=True)


def test_disabled_apply_gate_precedes_queue_read(tmp_path):
    with pytest.raises(PermissionError, match="writes are disabled"):
        service(tmp_path).decide("data/processed/static_update/review_queue.jsonl", candidate_id="missing", decision="approved", reviewer="Tester", apply=True)
