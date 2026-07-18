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

from fire_agent_demo.control_planes.resource_refresh.kg_rebuild import (
    DEFAULT_RULES_PATH,
    KGRebuildError,
    rebuild_kg_from_chunks,
)
from fire_agent_demo.control_planes.resource_refresh.static_update import write_jsonl


class TestKGRebuild(unittest.TestCase):
    def test_same_chunks_and_rules_produce_identical_graph_jsonl(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            chunks_path = tmp / "chunks.jsonl"
            write_jsonl(
                chunks_path,
                [
                    {
                        "chunk_id": "CHK_B",
                        "source_id": "SRC_REG_TEST",
                        "source_type": "regulation",
                        "title": "Test Regulation",
                        "text": "疏散通道不得堵塞，应保持畅通。",
                        "quality_status": "ready",
                    },
                    {
                        "chunk_id": "CHK_A",
                        "source_id": "SRC_CASE_TEST",
                        "source_type": "case",
                        "title": "Test Accident",
                        "text": "事故暴露了安全出口被广告牌遮挡的主要问题，并提出整改和防范措施。",
                        "quality_status": "ready",
                    },
                ],
            )
            first_dir = tmp / "first"
            second_dir = tmp / "second"

            first = rebuild_kg_from_chunks(
                chunks_path=chunks_path,
                rules_path=DEFAULT_RULES_PATH,
                interim_dir=first_dir,
            )
            second = rebuild_kg_from_chunks(
                chunks_path=chunks_path,
                rules_path=DEFAULT_RULES_PATH,
                interim_dir=second_dir,
            )

            self.assertEqual(first["rebuild_id"], second["rebuild_id"])
            for filename in ("entities.jsonl", "relations.jsonl", "triples.jsonl"):
                self.assertEqual(
                    (first_dir / filename).read_bytes(),
                    (second_dir / filename).read_bytes(),
                )
            triples = [
                json.loads(line)
                for line in (first_dir / "triples.jsonl")
                .read_text(encoding="utf-8")
                .splitlines()
            ]
            self.assertGreaterEqual(len(triples), 3)
            self.assertTrue(all(item["source_chunk_id"].startswith("CHK_") for item in triples))

    def test_processed_promotion_requires_human_approval_context(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            chunks_path = tmp / "chunks.jsonl"
            write_jsonl(
                chunks_path,
                [
                    {
                        "chunk_id": "CHK_TEST",
                        "source_id": "SRC_REG_TEST",
                        "text": "安全出口不得封闭，应保持畅通。",
                        "quality_status": "ready",
                    }
                ],
            )
            with self.assertRaises(KGRebuildError):
                rebuild_kg_from_chunks(
                    chunks_path=chunks_path,
                    interim_dir=tmp / "interim",
                    processed_dir=tmp / "processed",
                    promote=True,
                )

            result = rebuild_kg_from_chunks(
                chunks_path=chunks_path,
                interim_dir=tmp / "interim",
                processed_dir=tmp / "processed",
                promote=True,
                approval_context={
                    "approved": True,
                    "reviewer": "unit_test",
                    "candidate_id": "UPD_TEST",
                },
            )
            self.assertTrue(result["processed_assets_modified"])
            self.assertTrue((tmp / "processed" / "triples.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
