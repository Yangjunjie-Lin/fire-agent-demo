from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from fire_agent_demo.rule_matcher import match_rules


def write_jsonl(path: Path, records: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as file:
        for record in records:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")


class TestRuleMatcher(unittest.TestCase):
    def test_matches_blocked_route_and_trapped_people_rules(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            rule_dir = Path(temp_dir)

            write_jsonl(
                rule_dir / "stable_rules.jsonl",
                [
                    {
                        "rule_id": "RULE_001",
                        "rule_text": "商场发生火灾时，应及时组织人员疏散并保持疏散通道畅通。",
                        "source_id": "SRC_REG_TEST",
                        "source_chunk_id": "chunk_001",
                        "title": "测试规则",
                        "rule_type": "emergency_action",
                    }
                ],
            )

            write_jsonl(
                rule_dir / "safety_constraints.jsonl",
                [
                    {
                        "constraint_id": "CONSTRAINT_001",
                        "rule_text": "不得占用、堵塞、封闭疏散通道和安全出口。",
                        "source_id": "SRC_REG_TEST",
                        "source_chunk_id": "chunk_002",
                        "title": "测试安全约束",
                        "priority": "high",
                    }
                ],
            )

            write_jsonl(
                rule_dir / "sop_templates.jsonl",
                [
                    {
                        "template_id": "SOP_001",
                        "template_text": "发现人员被困时，应优先确认被困位置并组织救援。",
                        "source_id": "SRC_SOP_TEST",
                        "source_chunk_id": "chunk_003",
                        "title": "测试SOP",
                    }
                ],
            )

            structured_incident = {
                "risk_signals": [
                    "fire",
                    "heavy_smoke",
                    "possible_trapped_people",
                    "blocked_evacuation_route",
                ],
                "retrieval_query_terms": [
                    "疏散通道",
                    "安全出口",
                    "人员被困",
                    "shopping mall",
                ],
                "building": {
                    "type": "large_commercial_complex",
                    "area": {
                        "type": "electrical_room",
                        "mentions": ["电气间"],
                    },
                },
                "incident": {
                    "fire_type": "electrical_fire",
                },
            }

            result = match_rules(
                structured_incident=structured_incident,
                rule_dir=rule_dir,
                top_k=5,
            )

            self.assertEqual(result["stage"], "rule_matcher_v1")
            self.assertGreaterEqual(result["match_count"], 3)
            self.assertLessEqual(len(result["matches"]), 5)

            matched_ids = {item["id"] for item in result["matches"]}

            self.assertIn("RULE_001", matched_ids)
            self.assertIn("CONSTRAINT_001", matched_ids)
            self.assertIn("SOP_001", matched_ids)

            top_match = result["matches"][0]
            self.assertIn(top_match["kind"], {"safety_constraint", "stable_rule", "sop_template"})
            self.assertGreater(top_match["score"], 0)

    def test_returns_empty_matches_for_unrelated_input(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            rule_dir = Path(temp_dir)

            write_jsonl(
                rule_dir / "stable_rules.jsonl",
                [
                    {
                        "rule_id": "RULE_001",
                        "rule_text": "消防控制室应实行每日值班制度。",
                    }
                ],
            )
            write_jsonl(rule_dir / "safety_constraints.jsonl", [])
            write_jsonl(rule_dir / "sop_templates.jsonl", [])

            structured_incident = {
                "risk_signals": [],
                "retrieval_query_terms": ["unrelated query"],
                "building": {},
                "incident": {},
            }

            result = match_rules(
                structured_incident=structured_incident,
                rule_dir=rule_dir,
                top_k=5,
            )

            self.assertEqual(result["stage"], "rule_matcher_v1")
            self.assertEqual(result["match_count"], 0)
            self.assertEqual(result["matches"], [])


if __name__ == "__main__":
    unittest.main()