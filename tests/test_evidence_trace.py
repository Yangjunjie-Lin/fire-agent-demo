from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.knowledge.evidence_trace import (  # noqa: E402
    build_graph_traces,
    load_evidence_trace_assets,
)


def write_jsonl(path: Path, rows: list[dict[str, object]]) -> None:
    path.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in rows),
        encoding="utf-8",
    )


class TestEvidenceTrace(unittest.TestCase):
    def test_evidence_chunks_can_be_read(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            evidence_dir = Path(temp_dir)

            write_jsonl(
                evidence_dir / "evidence_chunks.jsonl",
                [
                    {
                        "chunk_id": "CHK_TRACE_001",
                        "text": "疏散通道和安全出口应保持畅通。",
                        "source_id": "SRC_TEST",
                        "title": "测试法规",
                    }
                ],
            )

            assets = load_evidence_trace_assets(
                evidence_dir,
                candidate_kg_db_path=None,
            )

            self.assertEqual(len(assets["evidence_chunks"]), 1)
            self.assertEqual(
                assets["evidence_chunks"][0]["chunk_id"],
                "CHK_TRACE_001",
            )

    def test_graph_traces_can_be_built_from_triples(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            evidence_dir = Path(temp_dir)

            write_jsonl(
                evidence_dir / "evidence_chunks.jsonl",
                [
                    {
                        "chunk_id": "CHK_TRACE_001",
                        "text": "任何单位不得占用、堵塞、封闭疏散通道。",
                        "source_id": "SRC_TEST",
                        "title": "测试法规",
                    }
                ],
            )

            write_jsonl(
                evidence_dir / "entities.jsonl",
                [
                    {
                        "entity_id": "ENT_001",
                        "name": "疏散通道",
                        "entity_type": "safety_facility",
                    }
                ],
            )

            write_jsonl(
                evidence_dir / "relations.jsonl",
                [
                    {
                        "relation_id": "REL_001",
                        "source_entity": "疏散通道",
                        "relation_type": "MUST_REMAIN",
                        "target_entity": "畅通",
                        "source_chunk_id": "CHK_TRACE_001",
                        "supporting_quote": "疏散通道应保持畅通。",
                    }
                ],
            )

            write_jsonl(
                evidence_dir / "triples.jsonl",
                [
                    {
                        "triple_id": "TRI_001",
                        "subject": "单位",
                        "predicate": "不得占用",
                        "object": "疏散通道",
                        "source_chunk_id": "CHK_TRACE_001",
                        "evidence_quote": "任何单位不得占用、堵塞、封闭疏散通道。",
                    }
                ],
            )

            (evidence_dir / "kg_metadata.json").write_text(
                json.dumps(
                    {"version": "test"},
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            result = build_graph_traces(
                evidence_dir,
                candidate_kg_db_path=None,
            )

            self.assertEqual(result["stage"], "graphrag_evidence_trace_v1")
            self.assertEqual(result["loaded_chunk_count"], 1)
            self.assertEqual(result["loaded_entity_count"], 1)
            self.assertEqual(result["loaded_relation_count"], 1)
            self.assertEqual(result["loaded_triple_count"], 1)
            self.assertGreaterEqual(result["trace_count"], 1)
            self.assertFalse(result["llm_used"])
            self.assertIn("safety_boundary", result)
            self.assertTrue(
                result["safety_boundary"][
                    "evidence_bundle_is_assistive_explanation_only"
                ]
            )
            self.assertTrue(
                result["safety_boundary"][
                    "not_real_world_execution_authorization"
                ]
            )
            self.assertTrue(
                result["safety_boundary"][
                    "missing_evidence_means_local_kb_gap_only"
                ]
            )
            self.assertTrue(
                result["safety_boundary"][
                    "conflicting_evidence_requires_human_review"
                ]
            )

            first_trace = result["traces"][0]

            self.assertIn("TRACE_", first_trace["trace_id"])
            self.assertIn(first_trace["record_kind"], {"triple", "relation"})
            self.assertTrue(first_trace["record_id"])
            self.assertTrue(first_trace["chunk_id"])
            self.assertTrue(first_trace["source_entity"])
            self.assertTrue(first_trace["target_entity"])
            self.assertTrue(first_trace["relation_type"])
            self.assertEqual(
                first_trace["generation_method"],
                "deterministic_local_kg_trace",
            )

    def test_no_triples_or_relations_produces_no_fake_trace(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            evidence_dir = Path(temp_dir)

            write_jsonl(
                evidence_dir / "evidence_chunks.jsonl",
                [
                    {
                        "chunk_id": "CHK_TRACE_001",
                        "text": "只有 chunk，没有 KG 边。",
                        "source_id": "SRC_TEST",
                    }
                ],
            )

            result = build_graph_traces(
                evidence_dir,
                candidate_kg_db_path=None,
            )

            self.assertEqual(result["trace_count"], 0)
            self.assertEqual(result["traces"], [])
            self.assertFalse(result["llm_used"])
            self.assertIn("safety_boundary", result)
            self.assertTrue(
                result["safety_boundary"][
                    "evidence_bundle_is_assistive_explanation_only"
                ]
            )
            self.assertTrue(
                result["safety_boundary"][
                    "not_real_world_execution_authorization"
                ]
            )
            self.assertTrue(
                result["safety_boundary"][
                    "missing_evidence_means_local_kb_gap_only"
                ]
            )
            self.assertTrue(
                result["safety_boundary"][
                    "conflicting_evidence_requires_human_review"
                ]
            )

    def test_sqlite_candidate_table_names_can_be_read(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            evidence_dir = root / "evidence"
            evidence_dir.mkdir()
            db_path = root / "candidate_kg.db"

            connection = sqlite3.connect(db_path)
            try:
                connection.execute(
                    """
                    CREATE TABLE candidate_triples (
                        triple_id TEXT,
                        subject TEXT,
                        predicate TEXT,
                        object TEXT,
                        evidence_quote TEXT
                    )
                    """
                )
                connection.execute(
                    """
                    INSERT INTO candidate_triples
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        "TRI_ALIAS_001",
                        "evacuation route",
                        "must remain",
                        "clear",
                        "Evacuation routes must remain clear.",
                    ),
                )
                connection.commit()
            finally:
                connection.close()

            result = build_graph_traces(
                evidence_dir,
                candidate_kg_db_path=db_path,
            )

            self.assertEqual(result["loaded_triple_count"], 1)
            self.assertEqual(result["trace_count"], 1)
            self.assertEqual(result["traces"][0]["record_id"], "TRI_ALIAS_001")


if __name__ == "__main__":
    unittest.main()
