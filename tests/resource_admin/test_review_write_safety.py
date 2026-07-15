import hashlib
import json
import shutil
from fire_agent_demo.resource_admin.services.review_service import ReviewService


def test_review_defaults_to_dry_run(mini_control_plane):
    path = mini_control_plane["review"]; before = hashlib.sha256(path.read_bytes()).hexdigest()
    result = ReviewService(mini_control_plane["root"]).decide(path, candidate_id="CAND_1", decision="approved", reviewer="Tester")
    assert result["dry_run"] is True
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before


def test_applied_review_is_backed_up_atomic_and_audited(mini_control_plane, tmp_path):
    queue = tmp_path / "data/processed/static_update/review_queue.jsonl"
    queue.parent.mkdir(parents=True)
    shutil.copy2(mini_control_plane["review"], queue)
    result = ReviewService(tmp_path).decide(queue, candidate_id="CAND_1", decision="approved", reviewer="Tester", notes="verified", apply=True)
    record = json.loads(queue.read_text(encoding="utf-8").splitlines()[0])
    assert result["dry_run"] is False
    assert record["status"] == "approved" and record["approved_for_ingestion"] is True
    assert list((tmp_path / "outputs/resource_admin/backups").glob("*.jsonl"))
    assert (tmp_path / "outputs/resource_admin/audit/review_actions.jsonl").is_file()
    assert result["processed_assets_modified"] is False and result["kg_rebuilt"] is False
