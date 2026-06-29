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


class TestBehaviorToolIntegration(unittest.TestCase):
    def test_behavior_demo_includes_tool_results(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base_dir = Path(tmpdir)
            rule_dir = base_dir / "rules"
            evidence_dir = base_dir / "evidence"

            rule_dir.mkdir()
            evidence_dir.mkdir()

            write_jsonl(rule_dir / "stable_rules.jsonl", [])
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
            write_jsonl(rule_dir / "sop_templates.jsonl", [])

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
            write_jsonl(evidence_dir / "triples.jsonl", [])

            result = run_behavior_demo(
                "购物中心三楼电气间起火，现场浓烟较大，疑似有人被困，东侧疏散通道被杂物堵塞。",
                rule_dir=rule_dir,
                evidence_dir=evidence_dir,
                tool_dynamic_state={
                    "snapshot_id": "unit_test_empty_state",
                    "routes": {},
                    "sensors": {},
                    "equipment": {},
                    "resources": {},
                    "occupancy": {},
                    "_source_file": "unit_test",
                },
            )

            self.assertEqual(result["stage"], "behavior_demo_v4")
            self.assertIn("rule_matches", result)
            self.assertIn("evidence_results", result)
            self.assertIn("tool_results", result)

            tool_results = result["tool_results"]

            self.assertEqual(tool_results["stage"], "tool_runner_v3")
            self.assertEqual(
                tool_results["tool_mode"],
                "mock_dynamic_tools_with_state_store_and_dynamic_kg",
            )

            self.assertIn("get_route_status", tool_results["executed_tools"])
            self.assertIn("get_sensor_status", tool_results["executed_tools"])
            self.assertIn("get_equipment_status", tool_results["executed_tools"])
            self.assertIn("get_resource_status", tool_results["executed_tools"])
            self.assertIn("get_occupancy_status", tool_results["executed_tools"])

            route_results = tool_results["tool_results"]["get_route_status"]["results"]

            self.assertEqual(
                route_results["east_evacuation_route"]["status"],
                "blocked",
            )

            sensor_results = tool_results["tool_results"]["get_sensor_status"]["results"]
            sensor_state = next(iter(sensor_results.values()))

            self.assertTrue(sensor_state["fire_detected"])
            self.assertEqual(sensor_state["smoke_level"], "high")

            equipment_results = tool_results["tool_results"]["get_equipment_status"]["results"]

            self.assertEqual(
                equipment_results["power_cutoff"]["status"],
                "recommended_check",
            )

            occupancy_results = tool_results["tool_results"]["get_occupancy_status"][
                "results"
            ]

            self.assertEqual(
                occupancy_results["occupant_zone_3F_east"]["status"],
                "possible",
            )

            self.assertIn(
                "route_blocked_confirmed",
                tool_results["dynamic_risk_signals"],
            )
            self.assertIn(
                "high_smoke_confirmed",
                tool_results["dynamic_risk_signals"],
            )

            self.assertTrue(result["human_confirmation_required"])

    def test_behavior_demo_surfaces_stale_tool_warnings(self) -> None:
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
            write_jsonl(evidence_dir / "triples.jsonl", [])

            result = run_behavior_demo(
                "购物中心三楼起火，东侧疏散通道被杂物堵塞。",
                rule_dir=rule_dir,
                evidence_dir=evidence_dir,
                tool_dynamic_state={
                    "snapshot_id": "unit_test_stale_state",
                    "routes": {
                        "west_evacuation_route": {
                            "route_id": "west_evacuation_route",
                            "route_type": "evacuation_route",
                            "direction": "west",
                            "status": "available",
                            "source": "unit_test_state",
                            "confidence": 0.6,
                            "updated_at": "2026-01-01T00:00:00+00:00",
                            "ttl_seconds": 60,
                        }
                    },
                    "sensors": {},
                    "equipment": {},
                    "resources": {},
                    "occupancy": {},
                    "_source_file": "unit_test",
                },
            )

            tool_results = result["tool_results"]

            self.assertEqual(result["stage"], "behavior_demo_v4")
            self.assertEqual(tool_results["stage"], "tool_runner_v3")
            self.assertGreater(len(tool_results["stale_data_warnings"]), 0)
            self.assertTrue(result["human_confirmation_required"])


if __name__ == "__main__":
    unittest.main()
