from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from fire_agent_demo.behavior import run_behavior_demo


def write_jsonl(path: Path, rows: list[dict[str, object]]) -> None:
    path.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in rows),
        encoding="utf-8",
    )


class TestBehaviorEvidenceIntegration(unittest.TestCase):
    def test_behavior_demo_includes_evidence_results(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base_dir = Path(tmpdir)
            rule_dir = base_dir / "rules"
            evidence_dir = base_dir / "evidence"

            rule_dir.mkdir()
            evidence_dir.mkdir()

            write_jsonl(
                rule_dir / "stable_rules.jsonl",
                [],
            )
            write_jsonl(
                rule_dir / "safety_constraints.jsonl",
                [
                    {
                        "constraint_id": "SAFETY_TEST_001",
                        "constraint_type": "prohibition",
                        "constraint_statement": "不得占用、堵塞、封闭疏散通道、安全出口。",
                        "source_id": "SRC_TEST",
                        "source_chunk_id": "CHK_RULE_TEST",
                        "title": "测试安全约束",
                        "severity": "high",
                    }
                ],
            )
            write_jsonl(
                rule_dir / "sop_templates.jsonl",
                [],
            )

            write_jsonl(
                evidence_dir / "evidence_chunks.jsonl",
                [
                    {
                        "chunk_id": "CHK_EVIDENCE_TEST_001",
                        "text": "大型商业综合体内，疏散通道和安全出口应保持畅通，不得堵塞。",
                        "source_id": "SRC_TEST",
                        "source_group": "SRC_TEST",
                        "source_type": "regulation",
                        "title": "测试证据",
                        "language": "zh",
                        "page_start": 1,
                        "page_end": 1,
                    }
                ],
            )

            result = run_behavior_demo(
                "购物中心三楼起火，东侧疏散通道被杂物堵塞。",
                rule_dir=rule_dir,
                rule_top_k=3,
                evidence_dir=evidence_dir,
                evidence_top_k=3,
            )

            self.assertEqual(result["stage"], "behavior_demo_v3")
            self.assertIn("rule_matches", result)
            self.assertIn("evidence_results", result)

            evidence_results = result["evidence_results"]

            self.assertEqual(evidence_results["stage"], "evidence_retriever_v3")
            self.assertEqual(evidence_results["retriever_type"], "hybrid_vector_graphrag")
            self.assertEqual(evidence_results["loaded_chunk_count"], 1)
            self.assertGreater(evidence_results["match_count"], 0)
            self.assertEqual(
                evidence_results["matches"][0]["chunk_id"],
                "CHK_EVIDENCE_TEST_001",
            )
            self.assertIn(
                "疏散通道",
                evidence_results["matches"][0]["matched_terms"],
            )

    def test_behavior_demo_handles_no_evidence_matches(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base_dir = Path(tmpdir)
            rule_dir = base_dir / "rules"
            evidence_dir = base_dir / "evidence"

            rule_dir.mkdir()
            evidence_dir.mkdir()

            write_jsonl(rule_dir / "stable_rules.jsonl", [])
            write_jsonl(rule_dir / "safety_constraints.jsonl", [])
            write_jsonl(rule_dir / "sop_templates.jsonl", [])

            write_jsonl(
                evidence_dir / "evidence_chunks.jsonl",
                [
                    {
                        "chunk_id": "CHK_EVIDENCE_TEST_002",
                        "text": "消防档案应定期整理归档。",
                        "source_id": "SRC_TEST",
                        "title": "测试证据",
                    }
                ],
            )

            result = run_behavior_demo(
                "今天只是普通巡检，暂未发现起火、浓烟或人员被困。",
                rule_dir=rule_dir,
                evidence_dir=evidence_dir,
                evidence_top_k=3,
            )

            evidence_results = result["evidence_results"]

            self.assertEqual(result["stage"], "behavior_demo_v3")
            self.assertEqual(evidence_results["loaded_chunk_count"], 1)
            self.assertEqual(evidence_results["match_count"], 0)
            self.assertEqual(evidence_results["matches"], [])


if __name__ == "__main__":
    unittest.main()