from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

from fire_agent_demo.shared.paths import REPO_ROOT

SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.control_planes.resource_refresh.static_update import run_static_update_sampling


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def append_jsonl(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


class TestStaticUpdateDiscoveredSources(unittest.TestCase):
    def test_discovered_metadata_record_becomes_review_candidate(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            raw_root = tmp / "data" / "raw"
            base_html = raw_root / "sop" / "base" / "BASE_FIRE_SOP.html"
            child_html = raw_root / "sop" / "base" / "BASE_FIRE_SOP_DOC_ABC.html"
            base_html.parent.mkdir(parents=True, exist_ok=True)
            base_html.write_text("<html><body>fire safety evacuation plan</body></html>", encoding="utf-8")
            child_html.write_text("<html><body>emergency response fire alarm</body></html>", encoding="utf-8")

            watchlist_path = tmp / "watchlist.json"
            write_json(
                watchlist_path,
                {
                    "stage": "static_watchlist_v1",
                    "sources": [
                        {
                            "source_id": "BASE_FIRE_SOP",
                            "title": "Base Fire SOP",
                            "category": "sop",
                            "source_url": "https://example.test/base",
                            "spider_name": "curated_fire_docs",
                            "target_folder": str(base_html.parent),
                            "sample_frequency": "monthly",
                            "priority": "high",
                            "requires_human_review": True,
                        }
                    ],
                },
            )
            append_jsonl(
                raw_root / "curated_fire_docs_metadata.jsonl",
                {
                    "source_id": "BASE_FIRE_SOP",
                    "title": "Base Fire SOP",
                    "category": "sop",
                    "source_url": "https://example.test/base",
                    "raw_path": str(base_html),
                    "file_type": "html",
                    "spider_name": "curated_fire_docs",
                    "status": "downloaded",
                },
            )
            append_jsonl(
                raw_root / "curated_fire_docs_metadata.jsonl",
                {
                    "source_id": "BASE_FIRE_SOP_DOC_ABC",
                    "parent_source_id": "BASE_FIRE_SOP",
                    "source_group": "Base Fire SOP",
                    "title": "Child Fire SOP",
                    "category": "sop",
                    "source_url": "https://example.test/base/child",
                    "raw_path": str(child_html),
                    "file_type": "html",
                    "spider_name": "curated_fire_docs",
                    "status": "downloaded",
                },
            )

            result = run_static_update_sampling(
                watchlist_path=watchlist_path,
                raw_root=raw_root,
                previous_state={"sources": {}},
                spiders=["curated_fire_docs"],
                persist=False,
            )

            self.assertEqual(2, result["watchlist_source_count"])
            self.assertEqual(1, result["discovered_metadata_source_count"])
            self.assertEqual(2, result["candidate_count"])
            source_ids = {item["source_id"] for item in result["source_statuses"]}
            self.assertIn("BASE_FIRE_SOP_DOC_ABC", source_ids)


if __name__ == "__main__":
    unittest.main()
