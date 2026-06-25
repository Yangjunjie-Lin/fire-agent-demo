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


class TestBehaviorRuleMatcherIntegration(unittest.TestCase):
    def test_behavior_demo_includes_rule_matches(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            rule_dir = Path(tmpdir)

            write_jsonl(
                rule_dir / "stable_rules.jsonl",
                [
                    {
                        "rule_id": "RULE_TEST_001",
                        "rule_type": "general_rule",
                        "rule_statement": "消防控制室应确认火灾报警信息并启动应急处置流程。",
                        "source_id": "SRC_TEST",
                        "source_chunk_id": "CHK_TEST_RULE",
                        "title": "测试规则",
                        "priority": "medium",
                    }
                ],
            )

            write_jsonl(
                rule_dir / "safety_constraints.jsonl",
                [
                    {
                        "constraint_id": "SAFETY_TEST_001",
                        "constraint_type": "prohibition",
                        "constraint_statement": "不得占用、堵塞、封闭疏散通道、安全出口。",
                        "source_id": "SRC_TEST",
                        "source_chunk_id": "CHK_TEST_SAFETY",
                        "title": "测试安全约束",
                        "severity": "high",
                    }
                ],
            )

            write_jsonl(rule_dir / "sop_templates.jsonl", [])

            result = run_behavior_demo(
                "购物中心三楼起火，东侧疏散通道被杂物堵塞。",
                rule_dir=rule_dir,
                rule_top_k=3,
            )

            self.assertEqual(result["stage"], "behavior_demo_v4")
            self.assertIn("rule_matches", result)

            rule_matches = result["rule_matches"]

            self.assertEqual(rule_matches["loaded_record_count"], 2)
            self.assertGreater(rule_matches["match_count"], 0)
            self.assertGreater(len(rule_matches["matches"]), 0)

            top_match = rule_matches["matches"][0]

            self.assertEqual(top_match["id"], "SAFETY_TEST_001")
            self.assertEqual(top_match["kind"], "safety_constraint")
            self.assertEqual(top_match["priority"], "high")
            self.assertEqual(top_match["rule_type"], "prohibition")
            self.assertIn("堵塞", top_match["matched_terms"])

    def test_behavior_demo_handles_no_rule_matches(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            rule_dir = Path(tmpdir)

            write_jsonl(
                rule_dir / "stable_rules.jsonl",
                [
                    {
                        "rule_id": "RULE_TEST_002",
                        "rule_type": "general_rule",
                        "rule_statement": "消防档案应定期整理归档。",
                        "source_id": "SRC_TEST",
                        "source_chunk_id": "CHK_TEST_RULE_2",
                        "title": "测试规则",
                        "priority": "low",
                    }
                ],
            )
            write_jsonl(rule_dir / "safety_constraints.jsonl", [])
            write_jsonl(rule_dir / "sop_templates.jsonl", [])

            result = run_behavior_demo(
                "今天只是普通巡检，暂未发现起火、浓烟或人员被困。",
                rule_dir=rule_dir,
                rule_top_k=3,
            )

            rule_matches = result["rule_matches"]

            self.assertEqual(rule_matches["loaded_record_count"], 1)
            self.assertEqual(rule_matches["match_count"], 0)
            self.assertEqual(rule_matches["matches"], [])


if __name__ == "__main__":
    unittest.main()