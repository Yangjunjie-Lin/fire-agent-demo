from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from fire_agent_demo.evidence_retriever import load_evidence_chunks, retrieve_evidence


def write_jsonl(path: Path, rows: list[dict[str, object]]) -> None:
    path.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in rows),
        encoding="utf-8",
    )


class TestEvidenceRetriever(unittest.TestCase):
    def test_loads_evidence_chunks(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            evidence_dir = Path(tmpdir)

            write_jsonl(
                evidence_dir / "evidence_chunks.jsonl",
                [
                    {
                        "chunk_id": "CHK_TEST_001",
                        "text": "安全出口和疏散通道应保持畅通。",
                        "source_id": "SRC_TEST",
                        "title": "测试法规",
                    }
                ],
            )

            chunks = load_evidence_chunks(evidence_dir)

            self.assertEqual(len(chunks), 1)
            self.assertEqual(chunks[0]["_chunk_id"], "CHK_TEST_001")
            self.assertIn("疏散通道", chunks[0]["_chunk_text"])

    def test_retrieves_relevant_evidence_for_blocked_route(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            evidence_dir = Path(tmpdir)

            write_jsonl(
                evidence_dir / "evidence_chunks.jsonl",
                [
                    {
                        "chunk_id": "CHK_TEST_001",
                        "text": "任何单位不得占用、堵塞、封闭疏散通道、安全出口。",
                        "source_id": "SRC_TEST",
                        "title": "测试消防法",
                        "source_type": "regulation",
                        "language": "zh",
                        "page_start": 1,
                        "page_end": 1,
                    },
                    {
                        "chunk_id": "CHK_TEST_002",
                        "text": "消防档案应定期整理归档。",
                        "source_id": "SRC_TEST",
                        "title": "测试管理制度",
                        "source_type": "regulation",
                        "language": "zh",
                    },
                ],
            )

            structured_incident = {
                "risk_signals": ["blocked_evacuation_route", "fire"],
                "retrieval_query_terms": [
                    "疏散通道",
                    "安全出口",
                    "堵塞",
                    "火灾",
                ],
            }

            result = retrieve_evidence(
                structured_incident,
                evidence_dir=evidence_dir,
                top_k=3,
            )

            self.assertEqual(result["stage"], "evidence_retriever_v3")
            self.assertEqual(result["retriever_type"], "hybrid_vector_graphrag")
            self.assertEqual(result["loaded_chunk_count"], 2)
            self.assertGreater(result["match_count"], 0)

            top_match = result["matches"][0]

            self.assertEqual(top_match["chunk_id"], "CHK_TEST_001")
            self.assertIn("疏散通道", top_match["matched_terms"])
            self.assertIn("堵塞", top_match["matched_terms"])

    def test_returns_empty_matches_for_unrelated_query(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            evidence_dir = Path(tmpdir)

            write_jsonl(
                evidence_dir / "evidence_chunks.jsonl",
                [
                    {
                        "chunk_id": "CHK_TEST_001",
                        "text": "消防档案应定期整理归档。",
                        "source_id": "SRC_TEST",
                        "title": "测试管理制度",
                    }
                ],
            )

            structured_incident = {
                "risk_signals": [],
                "retrieval_query_terms": ["完全无关词"],
            }

            result = retrieve_evidence(
                structured_incident,
                evidence_dir=evidence_dir,
                top_k=3,
            )

            self.assertEqual(result["loaded_chunk_count"], 1)
            self.assertEqual(result["match_count"], 0)
            self.assertEqual(result["matches"], [])
            
    def test_uses_triples_to_boost_linked_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            evidence_dir = Path(tmpdir)

            write_jsonl(
                evidence_dir / "evidence_chunks.jsonl",
                [
                    {
                        "chunk_id": "CHK_TEST_KG_001",
                        "text": "该条款说明了相关消防安全管理要求。",
                        "source_id": "SRC_TEST",
                        "title": "测试法规",
                        "source_type": "regulation",
                        "language": "zh",
                    }
                ],
            )

            write_jsonl(
                evidence_dir / "triples.jsonl",
                [
                    {
                        "triple_id": "TRIPLE_TEST_001",
                        "subject": "疏散通道",
                        "predicate": "应保持",
                        "object": "畅通",
                        "source_id": "SRC_TEST",
                        "source_chunk_id": "CHK_TEST_KG_001",
                    }
                ],
            )

            structured_incident = {
                "risk_signals": ["blocked_evacuation_route"],
                "retrieval_query_terms": [
                    "疏散通道",
                    "安全出口",
                    "堵塞",
                ],
            }

            result = retrieve_evidence(
                structured_incident,
                evidence_dir=evidence_dir,
                top_k=3,
            )

            self.assertEqual(result["stage"], "evidence_retriever_v3")
            self.assertEqual(result["retriever_type"], "hybrid_vector_graphrag")
            self.assertEqual(result["loaded_chunk_count"], 1)
            self.assertEqual(result["loaded_triple_count"], 1)
            self.assertEqual(result["triple_match_count"], 1)

            top_match = result["matches"][0]

            self.assertEqual(top_match["chunk_id"], "CHK_TEST_KG_001")
            self.assertEqual(top_match["keyword_score"], 0)
            self.assertGreater(top_match["kg_score"], 0)
            self.assertGreater(len(top_match["matched_triples"]), 0)
    
    def test_v3_returns_vector_and_graph_scores(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            evidence_dir = Path(tmpdir)

            write_jsonl(
                evidence_dir / "evidence_chunks.jsonl",
                [
                    {
                        "chunk_id": "CHK_TEST_V3_001",
                        "text": "疏散通道和安全出口应保持畅通，不得堵塞。",
                        "source_id": "SRC_TEST",
                        "title": "测试法规",
                        "source_type": "regulation",
                        "language": "zh",
                    },
                    {
                        "chunk_id": "CHK_TEST_V3_002",
                        "text": "该条款说明相关消防设施的日常管理要求。",
                        "source_id": "SRC_TEST",
                        "title": "测试法规邻居",
                        "source_type": "regulation",
                        "language": "zh",
                    },
                ],
            )

            write_jsonl(
                evidence_dir / "triples.jsonl",
                [
                    {
                        "triple_id": "TRIPLE_TEST_V3_001",
                        "subject": "疏散通道",
                        "predicate": "requires_status",
                        "object": "畅通",
                        "source_chunk_id": "CHK_TEST_V3_001",
                    },
                    {
                        "triple_id": "TRIPLE_TEST_V3_002",
                        "subject": "疏散通道",
                        "predicate": "related_to",
                        "object": "消防设施",
                        "source_chunk_id": "CHK_TEST_V3_002",
                    },
                ],
            )

            structured_incident = {
                "raw_text": "商场疏散通道被堵塞",
                "risk_signals": ["blocked_evacuation_route"],
                "retrieval_query_terms": [
                    "疏散通道",
                    "安全出口",
                    "堵塞",
                ],
            }

            result = retrieve_evidence(
                structured_incident,
                evidence_dir=evidence_dir,
                top_k=2,
            )

            self.assertEqual(result["stage"], "evidence_retriever_v3")
            self.assertEqual(result["retriever_type"], "hybrid_vector_graphrag")
            self.assertEqual(result["loaded_chunk_count"], 2)
            self.assertEqual(result["loaded_triple_count"], 2)
            self.assertGreater(result["match_count"], 0)

            top_match = result["matches"][0]

            self.assertIn("vector_score", top_match)
            self.assertIn("kg_score", top_match)
            self.assertIn("graph_score", top_match)
            self.assertIn("graph_paths", top_match)
            self.assertGreater(top_match["vector_score"], 0)


if __name__ == "__main__":
    unittest.main()