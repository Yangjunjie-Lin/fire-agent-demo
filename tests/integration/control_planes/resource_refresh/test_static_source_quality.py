from __future__ import annotations

import sys
from pathlib import Path
import unittest

from fire_agent_demo.shared.paths import REPO_ROOT

SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.control_planes.resource_refresh.static_update import DEFAULT_WATCHLIST_PATH, load_static_watchlist
from fire_agent_demo.control_planes.resource_refresh.source_quality import summarize_static_watchlist_quality


class TestStaticSourceQuality(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources = load_static_watchlist(DEFAULT_WATCHLIST_PATH)
        cls.report = summarize_static_watchlist_quality(cls.sources)

    def test_watchlist_has_expected_source_volume(self):
        self.assertGreaterEqual(self.report["source_count"], 15)

    def test_watchlist_passes_quality_gate(self):
        self.assertTrue(self.report["passed"], self.report["issues"])
        self.assertEqual(0, self.report["error_count"], self.report["issues"])

    def test_core_source_categories_are_covered(self):
        categories = self.report["category_counts"]
        self.assertGreaterEqual(categories.get("regulation", 0), 4)
        self.assertGreaterEqual(categories.get("sop", 0), 4)
        self.assertGreaterEqual(categories.get("case", 0), 3)

    def test_fire_safety_regulations_require_review(self):
        for source in self.sources:
            with self.subTest(source_id=source.get("source_id")):
                self.assertTrue(source.get("requires_human_review"))

    def test_detects_invalid_category_folder_mismatch(self):
        bad_source = {
            "source_id": "BAD_REG_SOURCE",
            "title": "Bad regulation source",
            "category": "regulation",
            "source_url": "https://example.test/fire-regulation",
            "spider_name": "curated_fire_docs",
            "target_folder": "data/raw/cases/bad_regulation",
            "sample_frequency": "monthly",
            "priority": "high",
            "requires_human_review": True,
        }
        report = summarize_static_watchlist_quality([bad_source])
        self.assertFalse(report["passed"])
        self.assertTrue(
            any(issue["field"] == "target_folder" for issue in report["issues"]),
            report["issues"],
        )


if __name__ == "__main__":
    unittest.main()
