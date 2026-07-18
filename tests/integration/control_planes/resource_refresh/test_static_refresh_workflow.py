from __future__ import annotations

import json
import sys
from pathlib import Path
import tempfile
import unittest

from fire_agent_demo.shared.paths import REPO_ROOT

SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.control_planes.resource_refresh.static_update import write_jsonl
from fire_agent_demo.control_planes.resource_refresh.static_refresh_workflow import (
    decide_review_item,
    list_review_items,
)


def sample_review_item(candidate_id: str = "UPD_TEST_APPROVE") -> dict:
    return {
        "review_item_id": f"REV_{candidate_id}",
        "candidate_id": candidate_id,
        "source_id": "SRC_REG_TEST",
        "title": "Test Fire Regulation",
        "category": "regulation",
        "source_url": "https://example.test/regulation",
        "raw_path": "data/raw/regulations/test.html",
        "change_status": "new",
        "previous_raw_hash": None,
        "current_raw_hash": "raw-hash",
        "previous_clean_text_hash": None,
        "current_clean_text_hash": "clean-hash",
        "created_at": "2026-01-01T00:00:00+00:00",
        "status": "pending",
        "ai_review": {
            "review_method": "deterministic_fallback",
            "status": "needs_human_review",
            "confidence_score": 0.5,
            "confidence_level": "medium",
            "uncertainty_flags": ["manual_review_required"],
            "review_recommendation": "needs_human_review",
        },
        "human_review": None,
        "approved_for_ingestion": False,
        "auto_ingestion_allowed": False,
        "processed_asset_update_allowed": False,
    }


class TestStaticRefreshWorkflow(unittest.TestCase):
    def test_pending_list_reads_review_queue(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            queue_path = tmp / "review_queue.jsonl"
            audit_path = tmp / "audit.jsonl"
            write_jsonl(queue_path, [sample_review_item()])

            result = list_review_items(
                review_queue_path=queue_path,
                audit_log_path=audit_path,
            )

            self.assertEqual("static_refresh_review_list_v1", result["stage"])
            self.assertEqual(1, result["summary"]["pending_count"])
            self.assertEqual("UPD_TEST_APPROVE", result["items"][0]["candidate_id"])
            self.assertTrue(audit_path.exists())

    def test_approve_writes_processed_manifest_and_audit(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            queue_path = tmp / "review_queue.jsonl"
            audit_path = tmp / "audit.jsonl"
            approved_path = tmp / "processed" / "approved_items.jsonl"
            manifest_path = tmp / "processed" / "manifest.json"
            plan_path = tmp / "interim" / "approved_ingestion_plan.json"
            report_path = tmp / "interim" / "approved_ingestion_plan.md"
            write_jsonl(queue_path, [sample_review_item()])

            result = decide_review_item(
                candidate_id="UPD_TEST_APPROVE",
                decision="approve",
                reviewer="unit_test",
                review_notes="approved for test",
                review_queue_path=queue_path,
                audit_log_path=audit_path,
                approved_items_path=approved_path,
                approved_manifest_path=manifest_path,
                ingestion_plan_path=plan_path,
                ingestion_plan_report_path=report_path,
                auto_rebuild_kg_after_approval=False,
            )

            self.assertEqual("approved", result["decision"])
            self.assertTrue(approved_path.exists())
            self.assertTrue(manifest_path.exists())
            self.assertTrue(plan_path.exists())
            self.assertTrue(report_path.exists())
            approved_lines = [json.loads(line) for line in approved_path.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(1, len(approved_lines))
            self.assertTrue(approved_lines[0]["approved_for_ingestion"])
            self.assertTrue(audit_path.exists())

    def test_approve_automatically_rebuilds_processed_kg(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            raw_root = tmp / "data" / "raw"
            raw_document = raw_root / "regulations" / "SRC_REG_TEST.html"
            raw_document.parent.mkdir(parents=True, exist_ok=True)
            raw_document.write_text(
                "<html><body>疏散通道不得堵塞，应始终保持畅通。</body></html>",
                encoding="utf-8",
            )
            write_jsonl(
                raw_root / "test_metadata.jsonl",
                [
                    {
                        "source_id": "SRC_REG_TEST",
                        "title": "Test Fire Regulation",
                        "category": "regulation",
                        "raw_path": str(raw_document),
                    }
                ],
            )
            queue_path = tmp / "review_queue.jsonl"
            audit_path = tmp / "audit.jsonl"
            approved_path = tmp / "processed" / "approved_items.jsonl"
            manifest_path = tmp / "processed" / "manifest.json"
            plan_path = tmp / "interim" / "approved_ingestion_plan.json"
            report_path = tmp / "interim" / "approved_ingestion_plan.md"
            kg_build_root = tmp / "interim" / "approved_build"
            processed_4b_dir = tmp / "processed" / "4B_fire_kg_graphrag"
            write_jsonl(queue_path, [sample_review_item()])

            result = decide_review_item(
                candidate_id="UPD_TEST_APPROVE",
                decision="approve",
                reviewer="unit_test",
                review_notes="approved and rebuild",
                review_queue_path=queue_path,
                audit_log_path=audit_path,
                approved_items_path=approved_path,
                approved_manifest_path=manifest_path,
                ingestion_plan_path=plan_path,
                ingestion_plan_report_path=report_path,
                raw_root=raw_root,
                kg_build_root=kg_build_root,
                processed_4b_dir=processed_4b_dir,
            )

            self.assertEqual("completed", result["automatic_kg_rebuild"]["status"])
            self.assertTrue(result["safety_boundary"]["actual_kg_triple_rebuild_performed"])
            self.assertTrue((processed_4b_dir / "evidence_chunks.jsonl").exists())
            self.assertTrue((processed_4b_dir / "entities.jsonl").exists())
            triples = [
                json.loads(line)
                for line in (processed_4b_dir / "triples.jsonl")
                .read_text(encoding="utf-8")
                .splitlines()
            ]
            self.assertEqual(1, len(triples))
            self.assertEqual("requires_status", triples[0]["relation"])

    def test_reject_does_not_write_processed_manifest(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            queue_path = tmp / "review_queue.jsonl"
            audit_path = tmp / "audit.jsonl"
            approved_path = tmp / "processed" / "approved_items.jsonl"
            manifest_path = tmp / "processed" / "manifest.json"
            plan_path = tmp / "interim" / "approved_ingestion_plan.json"
            report_path = tmp / "interim" / "approved_ingestion_plan.md"
            write_jsonl(queue_path, [sample_review_item("UPD_TEST_REJECT")])

            result = decide_review_item(
                candidate_id="UPD_TEST_REJECT",
                decision="reject",
                reviewer="unit_test",
                review_notes="rejected for test",
                review_queue_path=queue_path,
                audit_log_path=audit_path,
                approved_items_path=approved_path,
                approved_manifest_path=manifest_path,
                ingestion_plan_path=plan_path,
                ingestion_plan_report_path=report_path,
            )

            self.assertEqual("rejected", result["decision"])
            self.assertFalse(approved_path.exists())
            self.assertFalse(manifest_path.exists())
            self.assertFalse(plan_path.exists())
            self.assertFalse(report_path.exists())
            self.assertTrue(audit_path.exists())


if __name__ == "__main__":
    unittest.main()
