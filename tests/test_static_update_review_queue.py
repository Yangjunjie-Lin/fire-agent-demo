from __future__ import annotations

import sys
import tempfile
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.foundation.review_queue import (  # noqa: E402
    apply_human_review_decision,
    build_review_item,
    deterministic_fallback_review,
    generate_review_queue,
    load_review_queue,
    merge_review_queue,
)
from fire_agent_demo.foundation.static_update import write_jsonl  # noqa: E402


def make_candidate() -> dict[str, object]:
    return {
        "candidate_id": "UPD_TEST_001",
        "source_id": "SRC_TEST_001",
        "title": "Test Source",
        "category": "regulation",
        "source_url": "https://example.com/test",
        "raw_path": "data/raw/test/SRC_TEST_001.html",
        "change_status": "changed",
        "previous_raw_hash": "raw-a",
        "current_raw_hash": "raw-b",
        "previous_clean_text_hash": "clean-a",
        "current_clean_text_hash": "clean-b",
        "requires_human_review": True,
        "review_status": "pending",
        "approved_for_ingestion": False,
        "auto_ingestion_allowed": False,
    }


class TestStaticUpdateReviewQueue(unittest.TestCase):
    def test_update_candidate_can_become_pending_review_item(self):
        candidate = make_candidate()
        review = deterministic_fallback_review(candidate)
        item = build_review_item(candidate, ai_review=review)

        self.assertEqual(item["candidate_id"], "UPD_TEST_001")
        self.assertEqual(item["status"], "pending")
        self.assertFalse(item["approved_for_ingestion"])
        self.assertFalse(item["auto_ingestion_allowed"])
        self.assertFalse(item["processed_asset_update_allowed"])

    def test_ai_review_fallback_does_not_auto_approve(self):
        candidate = make_candidate()
        review = deterministic_fallback_review(candidate)

        self.assertEqual(review["status"], "needs_human_review")
        self.assertEqual(review["confidence_score"], 0.5)
        self.assertEqual(review["confidence_level"], "medium")
        self.assertFalse(review["approved_for_ingestion"])
        self.assertIn("manual_review_required", review["uncertainty_flags"])

    def test_generate_review_queue_from_candidates_without_llm(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            candidates_path = Path(temp_dir) / "update_candidates.jsonl"
            review_queue_path = Path(temp_dir) / "review_queue.jsonl"

            write_jsonl(candidates_path, [make_candidate()])

            summary = generate_review_queue(
                candidates_path=candidates_path,
                review_queue_path=review_queue_path,
                use_llm=False,
                persist=True,
            )

            self.assertEqual(summary["candidate_count"], 1)
            self.assertEqual(summary["review_item_count"], 1)
            self.assertEqual(summary["pending_count"], 1)
            self.assertFalse(summary["auto_ingestion_allowed"])
            self.assertFalse(summary["processed_asset_update_allowed"])

            queue = load_review_queue(review_queue_path)

            self.assertEqual(len(queue), 1)
            self.assertEqual(queue[0]["status"], "pending")
            self.assertFalse(queue[0]["approved_for_ingestion"])

    def test_merge_review_queue_preserves_human_approval(self):
        existing = [
            {
                "candidate_id": "UPD_TEST_001",
                "status": "approved",
                "human_review": {
                    "reviewer": "human_reviewer",
                    "decision": "approved",
                    "reviewed_at": "2026-06-30T00:00:00+00:00",
                },
                "approved_for_ingestion": True,
                "ai_review": {"confidence_level": "medium"},
            }
        ]
        new = [
            {
                "candidate_id": "UPD_TEST_001",
                "status": "pending",
                "human_review": None,
                "approved_for_ingestion": False,
                "ai_review": {"confidence_level": "low"},
            }
        ]

        merged = merge_review_queue(existing, new)

        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["status"], "approved")
        self.assertTrue(merged[0]["approved_for_ingestion"])
        self.assertEqual(merged[0]["human_review"]["decision"], "approved")

    def test_human_approved_sets_approved_for_ingestion_true(self):
        candidate = make_candidate()
        item = build_review_item(
            candidate,
            ai_review=deterministic_fallback_review(candidate),
        )

        updated = apply_human_review_decision(
            [item],
            candidate_id="UPD_TEST_001",
            decision="approved",
            reviewer="human_reviewer",
            review_notes="Reviewed and approved for future ingestion.",
        )

        self.assertEqual(updated[0]["status"], "approved")
        self.assertTrue(updated[0]["approved_for_ingestion"])
        self.assertEqual(
            updated[0]["human_review"]["decision"],
            "approved",
        )

    def test_human_rejected_keeps_approved_for_ingestion_false(self):
        candidate = make_candidate()
        item = build_review_item(
            candidate,
            ai_review=deterministic_fallback_review(candidate),
        )

        updated = apply_human_review_decision(
            [item],
            candidate_id="UPD_TEST_001",
            decision="rejected",
            reviewer="human_reviewer",
            review_notes="Not suitable.",
        )

        self.assertEqual(updated[0]["status"], "rejected")
        self.assertFalse(updated[0]["approved_for_ingestion"])

    def test_human_needs_revision_keeps_approved_for_ingestion_false(self):
        candidate = make_candidate()
        item = build_review_item(
            candidate,
            ai_review=deterministic_fallback_review(candidate),
        )

        updated = apply_human_review_decision(
            [item],
            candidate_id="UPD_TEST_001",
            decision="needs_revision",
            reviewer="human_reviewer",
            review_notes="Need better source metadata.",
        )

        self.assertEqual(updated[0]["status"], "needs_revision")
        self.assertFalse(updated[0]["approved_for_ingestion"])


if __name__ == "__main__":
    unittest.main()
