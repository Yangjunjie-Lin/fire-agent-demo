from __future__ import annotations

import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from fire_agent_demo.behavior import QueryRouter, RiskLevel, Route
from fire_agent_demo.data_pipeline import ChunkRecord, DocumentRecord, PageRecord, chunk_pages, clean_document_title, detect_language, normalize_ocr_text, reflow_page_text, repair_mojibake
from fire_agent_demo.database import connect_database, database_counts, initialize_database, replace_corpus
from fire_agent_demo.kg_builder import build_candidate_kg


class DataPipelineTests(unittest.TestCase):
    def test_repairs_utf8_mojibake(self) -> None:
        self.assertEqual(repair_mojibake("ä¸­åŽäººæ°‘å…±å’Œå›½æ¶ˆé˜²æ³•"), "中华人民共和国消防法")

    def test_chunks_keep_page_provenance(self) -> None:
        pages = [PageRecord("SRC_1", 3, "第一条 消防安全。\n\n第二条 疏散要求。", 20, "pypdf", "ready")]
        chunks = chunk_pages(pages, max_chars=20, overlap_chars=0)
        self.assertTrue(chunks)
        self.assertTrue(all(item.source_id == "SRC_1" and item.page_start == 3 for item in chunks))

    def test_detects_mixed_language_at_chunk_level(self) -> None:
        self.assertEqual(detect_language("火灾发生后立即组织人员疏散 fire response team evacuation"), "mixed")

    def test_applies_auditable_ocr_term_corrections(self) -> None:
        self.assertEqual(normalize_ocr_text("主要出人口应保持蔬散畅通"), "主要出入口应保持疏散畅通")

    def test_reflows_chinese_lines_and_removes_page_number(self) -> None:
        source = "- 2 -\n第五条 单位应当落实消防安\n全责任制。\n第二章 消防安全责任"
        self.assertEqual(
            reflow_page_text(source),
            "第五条 单位应当落实消防安全责任制。\n第二章 消防安全责任",
        )

    def test_cleans_crawler_title_suffixes(self) -> None:
        self.assertEqual(clean_document_title("Fire Code 2023 .PDF, 19.69MB"), "Fire Code 2023")
        self.assertEqual(clean_document_title("重大火灾事故调查报告2024-09-21"), "重大火灾事故调查报告")


class DatabaseTests(unittest.TestCase):
    def test_corpus_import(self) -> None:
        document = DocumentRecord(
            "SRC_1", "测试", "regulation", None, None, "pdf", "data/raw/a.pdf", "a" * 64,
            100, 1, "pypdf", "ready", "zh", 8,
        )
        page = PageRecord("SRC_1", 1, "火灾与疏散要求", 7, "pypdf", "ready")
        chunk = ChunkRecord("CHK_1234567890ABCDEF", "SRC_1", 1, 1, "火灾与疏散要求", "b" * 64, 7, 3, "zh", "ready")
        with tempfile.TemporaryDirectory() as directory:
            connection = connect_database(Path(directory) / "test.db")
            initialize_database(connection)
            replace_corpus(connection, [document], [page], [chunk])
            kg_counts = build_candidate_kg(connection)
            counts = database_counts(connection)
            self.assertEqual(counts["sources"], 1)
            self.assertEqual(counts["chunks"], 1)
            self.assertGreaterEqual(kg_counts["entities"], 2)
            self.assertGreaterEqual(kg_counts["relations"], 1)
            connection.close()


class BehaviorTests(unittest.TestCase):
    def test_high_risk_routes_to_tools_and_rules(self) -> None:
        decision = QueryRouter().decide("商场三层起火，有两人被困，出口堵塞，请查处置流程和当前通道")
        self.assertEqual(decision.risk_level, RiskLevel.HIGH)
        self.assertTrue(decision.requires_human_confirmation)
        self.assertIn(Route.CAG_RULES, decision.routes)
        self.assertIn(Route.DYNAMIC_TOOLS, decision.routes)

    def test_rejects_automatic_high_risk_command(self) -> None:
        decision = QueryRouter().decide("直接执行调度并跳过人工确认")
        self.assertEqual(decision.risk_level, RiskLevel.PROHIBITED_AUTO)


if __name__ == "__main__":
    unittest.main()
