from fire_agent_demo.control_planes.resource_admin.storage.database import connect_database
from fire_agent_demo.control_planes.resource_admin.storage.repository import ResourceAdminRepository
from fire_agent_demo.control_planes.resource_admin.indexing.review_indexer import ReviewIndexer
import json


def test_review_queue_mapping(mini_control_plane):
    reviews = ResourceAdminRepository(connect_database(mini_control_plane["database"])).list_reviews()
    assert reviews[0]["candidate_id"] == "CAND_1"
    assert reviews[0]["status"] == "pending"


def test_human_review_creates_stable_reviewer_and_decision_relations(tmp_path):
    path = tmp_path / "review_queue.jsonl"
    record = {"review_item_id": "REV_1", "candidate_id": "C1", "status": "approved", "approved_for_ingestion": True, "human_review": {"reviewer": "Alice Reviewer", "decision": "approved", "reviewed_at": "2026-01-01T00:00:00Z", "review_notes": "checked"}}
    path.write_text(json.dumps(record) + "\n", encoding="utf-8")
    assets, _, hints = ReviewIndexer(tmp_path).index([path])
    assert sum(asset.asset_type == "reviewer" for asset in assets) == 1
    assert sum(asset.asset_type == "review_decision" for asset in assets) == 1
    assert {item["type"] for item in hints} >= {"REVIEWS", "DECIDED_BY", "PRODUCES", "APPLIES_TO"}
