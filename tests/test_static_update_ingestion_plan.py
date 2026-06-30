from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.foundation.ingestion_plan import (  # noqa: E402
    build_approved_ingestion_plan,
    build_markdown_ingestion_plan_report,
    generate_approved_ingestion_plan,
    select_approved_review_items,
)
from fire_agent_demo.foundation.static_update import write_jsonl  # noqa: E402


def make_review_item(
    *,
    candidate_id: str = "UPD_TEST_001",
    source_id: str = "SRC_TEST_001",
    status: str = "pending",
    approved_for_ingestion: bool = False,
    human_review: dict[str, object] | None = None,
) -> dict[str, object]:
    if human_review is None and status in {"approved", "rejected", "needs_revision"}:
        human_review = {
            "reviewer": "human_reviewer",
            "decision": status,
            "review_notes": f"Human decision: {status}",
            "reviewed_at": "2026-06-30T00:00:00+00:00",
        }

    return {
        "review_item_id": f"REV_{candidate_id}",
        "candidate_id": candidate_id,
        "source_id": source_id,
        "title": "Test Source",
        "category": "regulation",
        "source_url": "https://example.com/test",
        "raw_path": "data/raw/test/SRC_TEST_001.html",
        "change_status": "changed",
        "previous_raw_hash": "raw-a",
        "current_raw_hash": "raw-b",
        "previous_clean_text_hash": "clean-a",
        "current_clean_text_hash": "clean-b",
        "created_at": "2026-06-30T00:00:00+00:00",
        "status": status,
        "ai_review": {
            "review_method": "deterministic_fallback",
            "status": "needs_human_review",
            "confidence_score": 0.5,
            "confidence_level": "medium",
            "uncertainty_flags": ["manual_review_required"],
            "review_recommendation": "needs_human_review",
        },
        "human_review": human_review,
        "approved_for_ingestion": approved_for_ingestion,
        "auto_ingestion_allowed": False,
        "processed_asset_update_allowed": False,
    }


class TestStaticUpdateIngestionPlan(unittest.TestCase):
    def test_only_human_approved_items_are_selected(self):
        items = [
            make_review_item(
                candidate_id="UPD_APPROVED",
                status="approved",
                approved_for_ingestion=True,
            ),
            make_review_item(
                candidate_id="UPD_PENDING",
                status="pending",
                approved_for_ingestion=False,
            ),
            make_review_item(
                candidate_id="UPD_REJECTED",
                status="rejected",
                approved_for_ingestion=False,
            ),
            make_review_item(
                candidate_id="UPD_BAD_FLAG",
                status="approved",
                approved_for_ingestion=False,
            ),
            make_review_item(
                candidate_id="UPD_BAD_HUMAN_REVIEW",
                status="approved",
                approved_for_ingestion=True,
                human_review={"decision": "needs_revision"},
            ),
        ]

        approved = select_approved_review_items(items)

        self.assertEqual(len(approved), 1)
        self.assertEqual(approved[0]["candidate_id"], "UPD_APPROVED")

    def test_build_plan_is_dry_run_only(self):
        items = [
            make_review_item(
                status="approved",
                approved_for_ingestion=True,
            )
        ]

        plan = build_approved_ingestion_plan(items)

        self.assertEqual(
            plan["stage"],
            "approved_static_update_ingestion_plan_v1",
        )
        self.assertEqual(plan["mode"], "dry_run_plan_preview")
        self.assertEqual(
            plan["summary"]["approved_plan_item_count"],
            1,
        )
        self.assertFalse(plan["summary"]["actual_ingestion_performed"])
        self.assertFalse(plan["summary"]["auto_ingestion_allowed"])
        self.assertFalse(plan["summary"]["processed_asset_update_allowed"])
        self.assertFalse(plan["summary"]["database_update_allowed"])
        self.assertFalse(plan["summary"]["kg_update_allowed"])
        self.assertFalse(plan["summary"]["graphrag_index_update_allowed"])
        self.assertEqual(plan["summary"]["processed_asset_paths_touched"], [])
        self.assertIn(
            "data/processed/4A_cag_rules",
            plan["summary"]["future_static_processed_asset_paths"],
        )
        self.assertIn(
            "data/processed/4C_dynamic_tools",
            plan["summary"]["protected_not_updated_asset_paths"],
        )

    def test_plan_item_preview_lists_future_assets_without_writing_them(self):
        items = [
            make_review_item(
                status="approved",
                approved_for_ingestion=True,
            )
        ]

        plan = build_approved_ingestion_plan(items)
        plan_item = plan["plan_items"][0]
        preview = plan_item["future_ingestion_preview"]

        self.assertTrue(preview["dry_run_only"])
        self.assertFalse(preview["actual_ingestion_performed"])
        self.assertFalse(preview["auto_ingestion_allowed"])

        self.assertIn(
            "data/interim/cleaned_chunks/chunks.jsonl",
            preview["candidate_future_interim_assets"],
        )
        self.assertIn(
            "data/processed/fire_agent.db",
            preview["candidate_future_database_assets"],
        )
        self.assertIn(
            "data/processed/4A_cag_rules",
            preview["candidate_future_static_processed_assets"],
        )
        self.assertIn(
            "data/processed/4B_fire_kg_graphrag",
            preview["candidate_future_static_processed_assets"],
        )
        self.assertNotIn(
            "data/processed/4C_dynamic_tools",
            preview["candidate_future_static_processed_assets"],
        )
        self.assertIn(
            "data/processed/4C_dynamic_tools",
            preview["protected_not_updated_assets"],
        )

    def test_markdown_report_states_no_ingestion(self):
        items = [
            make_review_item(
                status="approved",
                approved_for_ingestion=True,
            )
        ]

        plan = build_approved_ingestion_plan(items)
        markdown = build_markdown_ingestion_plan_report(plan)

        self.assertIn("dry-run preview", markdown)
        self.assertIn("does not perform ingestion", markdown)
        self.assertIn("does not update `fire_agent.db`", markdown)
        self.assertIn("does not write 4A / 4B static processed assets", markdown)
        self.assertIn("4C dynamic tools are protected", markdown)
        self.assertIn("Future static processed assets", markdown)
        self.assertIn("Protected / not updated by static refresh", markdown)
        self.assertIn("does not call the KG builder", markdown)

    def test_generate_plan_writes_only_interim_plan_files(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)

            review_queue_path = root / "review_queue.jsonl"
            plan_path = root / "approved_ingestion_plan.json"
            report_path = root / "approved_ingestion_plan.md"

            processed_4a = root / "data" / "processed" / "4A_cag_rules"
            processed_4b = root / "data" / "processed" / "4B_fire_kg_graphrag"
            processed_4c = root / "data" / "processed" / "4C_dynamic_tools"

            for path in [processed_4a, processed_4b, processed_4c]:
                path.mkdir(parents=True)
                (path / "sentinel.txt").write_text(
                    "unchanged",
                    encoding="utf-8",
                )

            write_jsonl(
                review_queue_path,
                [
                    make_review_item(
                        status="approved",
                        approved_for_ingestion=True,
                    )
                ],
            )

            summary = generate_approved_ingestion_plan(
                review_queue_path=review_queue_path,
                plan_path=plan_path,
                report_path=report_path,
                persist=True,
            )

            self.assertTrue(plan_path.exists())
            self.assertTrue(report_path.exists())

            plan = json.loads(plan_path.read_text(encoding="utf-8"))

            self.assertEqual(
                plan["summary"]["approved_plan_item_count"],
                1,
            )
            self.assertFalse(summary["actual_ingestion_performed"])
            self.assertFalse(summary["processed_asset_update_allowed"])

            for path in [processed_4a, processed_4b, processed_4c]:
                self.assertEqual(
                    (path / "sentinel.txt").read_text(encoding="utf-8"),
                    "unchanged",
                )

    def test_no_approved_items_produces_empty_plan(self):
        items = [
            make_review_item(
                status="pending",
                approved_for_ingestion=False,
            ),
            make_review_item(
                status="rejected",
                approved_for_ingestion=False,
            ),
        ]

        plan = build_approved_ingestion_plan(items)

        self.assertEqual(
            plan["summary"]["approved_plan_item_count"],
            0,
        )
        self.assertEqual(plan["plan_items"], [])
        self.assertFalse(plan["summary"]["actual_ingestion_performed"])


if __name__ == "__main__":
    unittest.main()
