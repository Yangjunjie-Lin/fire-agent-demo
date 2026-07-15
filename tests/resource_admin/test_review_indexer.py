from fire_agent_demo.resource_admin.storage.database import connect_database
from fire_agent_demo.resource_admin.storage.repository import ResourceAdminRepository


def test_review_queue_mapping(mini_control_plane):
    reviews = ResourceAdminRepository(connect_database(mini_control_plane["database"])).list_reviews()
    assert reviews[0]["candidate_id"] == "CAND_1"
    assert reviews[0]["status"] == "pending"
