from __future__ import annotations

import hashlib
import json

import pytest

import fire_agent_demo.control_planes.resource_admin.services.review_service as module
from fire_agent_demo.control_planes.resource_admin.services.review_service import ReviewService


def test_readback_failure_rolls_back_and_audits(tmp_path, monkeypatch):
    queue = tmp_path / "data/processed/static_update/review_queue.jsonl"
    queue.parent.mkdir(parents=True)
    queue.write_text(json.dumps({"candidate_id": "C1", "status": "pending", "human_review": None, "approved_for_ingestion": False}) + "\n", encoding="utf-8")
    original_sha = hashlib.sha256(queue.read_bytes()).hexdigest()
    real_load = module.load_review_queue
    calls = 0

    def failing_readback(path):
        nonlocal calls
        calls += 1
        records = real_load(path)
        if calls == 2:
            records[0]["status"] = "corrupted"
        return records

    monkeypatch.setattr(module, "load_review_queue", failing_readback)
    service = ReviewService(tmp_path, allowed_review_queue_paths=("data/processed/static_update/review_queue.jsonl",), write_allowed=True)
    with pytest.raises(RuntimeError, match="original queue restored"):
        service.decide(queue, candidate_id="C1", decision="approved", reviewer="Tester", apply=True)
    assert hashlib.sha256(queue.read_bytes()).hexdigest() == original_sha
    audit = json.loads((tmp_path / "outputs/resource_admin/audit/review_actions.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert audit["action_status"] == "rolled_back"
    assert audit["restored_sha256"] == original_sha
    assert audit["failed"] is True and audit["rolled_back"] is True
