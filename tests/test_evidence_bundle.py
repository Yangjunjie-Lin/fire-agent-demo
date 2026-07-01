from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.knowledge.evidence_bundle import (  # noqa: E402
    build_evidence_bundles,
)


def write_jsonl(path: Path, rows: list[dict[str, object]]) -> None:
    path.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in rows),
        encoding="utf-8",
    )


def make_agent_brain() -> dict[str, object]:
    return {
        "stage": "agent_brain_v1",
        "candidate_actions": [
            {
                "action_id": "ACT_ROUTE_AVOID_BLOCKED",
                "action_type": "route_management",
                "title": "Avoid blocked evacuation route",
                "description": "Do not use the confirmed blocked route.",
                "targets": ["east_route"],
                "supporting_rule_ids": ["RULE_ROUTE_CLEAR"],
                "supporting_evidence_chunk_ids": ["CHK_ROUTE_001"],
                "requires_human_confirmation": True,
            }
        ],
        "blocked_actions": [
            {
                "blocked_action_id": "BLOCK_UNVERIFIED_WATER_SUPPRESSION",
                "title": "Do not use water before electrical safety confirmation",
                "reason": "Electrical fire requires power isolation confirmation.",
                "targets": ["electrical_fire"],
            }
        ],
        "missing_confirmations": [
            {
                "confirmation_id": "CONFIRM_POWER_ISOLATION",
                "question": "Has power been isolated?",
                "reason": "Electrical fire response depends on power isolation.",
            }
        ],
    }


def make_rule_matches() -> dict[str, object]:
    return {
        "stage": "rule_matcher_v1",
        "matches": [
            {
                "id": "RULE_ROUTE_CLEAR",
                "kind": "safety_constraint",
                "text": "任何单位不得占用、堵塞、封闭疏散通道、安全出口。",
                "rule_type": "prohibit_blocked_route",
                "matched_terms": ["疏散通道", "堵塞"],
                "source_id": "SRC_ROUTE",
                "source_chunk_id": "CHK_ROUTE_001",
            },
            {
                "id": "RULE_ELECTRICAL_CONFIRM",
                "kind": "safety_constraint",
                "text": "电气火灾处置前应确认断电和适用灭火方式。",
                "rule_type": "support_electrical_confirmation",
                "matched_terms": ["电气", "断电"],
                "source_id": "SRC_ELEC",
                "source_chunk_id": "CHK_ELEC_001",
            },
        ],
    }


def make_evidence_results() -> dict[str, object]:
    return {
        "stage": "evidence_retriever_v3",
        "matches": [
            {
                "chunk_id": "CHK_ROUTE_001",
                "source_id": "SRC_ROUTE",
                "title": "消防安全测试法规",
                "source_type": "regulation",
                "score": 9.0,
                "matched_terms": ["疏散通道", "堵塞"],
                "text": "任何单位不得占用、堵塞、封闭疏散通道、安全出口。",
            },
            {
                "chunk_id": "CHK_ELEC_001",
                "source_id": "SRC_ELEC",
                "title": "电气火灾测试规则",
                "source_type": "sop",
                "score": 8.0,
                "matched_terms": ["电气", "断电"],
                "text": "电气火灾处置前应确认断电和适用灭火方式。",
            },
        ],
    }


def make_graph_traces() -> list[dict[str, object]]:
    return [
        {
            "trace_id": "TRACE_0001",
            "source_id": "SRC_ROUTE",
            "chunk_id": "CHK_ROUTE_001",
            "source_entity": "单位",
            "relation_type": "不得占用",
            "target_entity": "疏散通道",
            "supporting_quote": "任何单位不得占用、堵塞、封闭疏散通道。",
            "confidence": 1.0,
        },
        {
            "trace_id": "TRACE_0002",
            "source_id": "SRC_ELEC",
            "chunk_id": "CHK_ELEC_001",
            "source_entity": "电气火灾",
            "relation_type": "需要确认",
            "target_entity": "断电状态",
            "supporting_quote": "电气火灾处置前应确认断电。",
            "confidence": 1.0,
        },
    ]


class TestEvidenceBundle(unittest.TestCase):
    def test_action_can_bind_evidence_bundle(self):
        result = build_evidence_bundles(
            agent_brain=make_agent_brain(),
            structured_incident={
                "risk_signals": ["blocked_evacuation_route", "electrical_risk"],
                "retrieval_query_terms": ["疏散通道", "堵塞", "电气", "断电"],
            },
            rule_matches=make_rule_matches(),
            evidence_results=make_evidence_results(),
            graph_traces=make_graph_traces(),
        )

        self.assertEqual(result["stage"], "graphrag_evidence_bundle_v1")
        self.assertGreaterEqual(result["bundle_count"], 1)
        self.assertFalse(result["llm_used"])

        first_bundle = result["bundles"][0]

        self.assertEqual(first_bundle["action_id"], "ACT_ROUTE_AVOID_BLOCKED")
        self.assertNotEqual(first_bundle["support_level"], "missing")
        self.assertTrue(first_bundle["source_chunks"])
        self.assertTrue(first_bundle["matched_rules"])
        self.assertTrue(first_bundle["graph_traces"])
        self.assertIn(
            first_bundle["evidence_status"],
            {"supported", "conflicting"},
        )

    def test_missing_evidence_is_identified(self):
        result = build_evidence_bundles(
            agent_brain={
                "candidate_actions": [
                    {
                        "action_id": "ACT_UNKNOWN",
                        "title": "Unknown unsupported action",
                        "description": "No evidence exists for this action.",
                    }
                ],
                "blocked_actions": [],
                "missing_confirmations": [],
            },
            structured_incident={},
            rule_matches={"matches": []},
            evidence_results={"matches": []},
            graph_traces=[],
        )

        self.assertEqual(result["bundle_count"], 1)
        bundle = result["bundles"][0]

        self.assertEqual(bundle["evidence_status"], "missing")
        self.assertEqual(bundle["support_level"], "missing")
        self.assertTrue(bundle["missing_evidence"])
        self.assertTrue(bundle["needs_human_review"])
        self.assertEqual(result["citation_audit"]["citation_coverage"], 0.0)
        self.assertEqual(len(result["missing_evidence_summary"]), 1)

    def test_citation_coverage_can_be_calculated(self):
        result = build_evidence_bundles(
            agent_brain=make_agent_brain(),
            structured_incident={
                "risk_signals": ["blocked_evacuation_route", "electrical_risk"],
                "retrieval_query_terms": ["疏散通道", "堵塞", "电气", "断电"],
            },
            rule_matches=make_rule_matches(),
            evidence_results=make_evidence_results(),
            graph_traces=make_graph_traces(),
        )

        audit = result["citation_audit"]

        self.assertEqual(audit["total_actions"], 3)
        self.assertGreaterEqual(audit["actions_with_evidence"], 1)
        self.assertGreaterEqual(audit["citation_coverage"], 0.0)
        self.assertLessEqual(audit["citation_coverage"], 1.0)

    def test_no_source_evidence_does_not_fabricate_evidence_ids(self):
        result = build_evidence_bundles(
            agent_brain={
                "candidate_actions": [
                    {
                        "action_id": "ACT_NO_EVIDENCE",
                        "title": "No evidence action",
                    }
                ],
                "blocked_actions": [],
                "missing_confirmations": [],
            },
            structured_incident={},
            rule_matches={"matches": []},
            evidence_results={"matches": []},
            graph_traces=[],
        )

        bundle = result["bundles"][0]

        self.assertEqual(bundle["source_chunks"], [])
        self.assertEqual(bundle["matched_rules"], [])
        self.assertEqual(bundle["graph_traces"], [])
        self.assertEqual(bundle["evidence_status"], "missing")
        self.assertFalse(bundle["llm_used"])

    def test_conflicting_evidence_candidate_requires_human_review(self):
        result = build_evidence_bundles(
            agent_brain={
                "candidate_actions": [
                    {
                        "action_id": "ACT_ROUTE_TEST",
                        "title": "Use or avoid route",
                        "description": "Route action about blocked evacuation route.",
                        "supporting_rule_ids": ["RULE_SUPPORT", "RULE_PROHIBIT"],
                    }
                ],
                "blocked_actions": [],
                "missing_confirmations": [],
            },
            structured_incident={
                "risk_signals": ["blocked_evacuation_route"],
                "retrieval_query_terms": ["疏散通道", "堵塞"],
            },
            rule_matches={
                "matches": [
                    {
                        "id": "RULE_SUPPORT",
                        "text": "疏散通道应保持畅通。",
                        "matched_terms": ["疏散通道"],
                    },
                    {
                        "id": "RULE_PROHIBIT",
                        "text": "不得占用、堵塞、封闭疏散通道。",
                        "matched_terms": ["疏散通道", "堵塞"],
                    },
                ]
            },
            evidence_results={"matches": []},
            graph_traces=[],
        )

        bundle = result["bundles"][0]

        self.assertEqual(bundle["evidence_status"], "conflicting")
        self.assertTrue(bundle["needs_human_review"])
        self.assertEqual(len(result["conflicting_evidence_summary"]), 1)

    def test_unrelated_support_and_prohibit_rules_do_not_conflict(self):
        result = build_evidence_bundles(
            agent_brain={
                "candidate_actions": [
                    {
                        "action_id": "ACT_ROUTE_AND_ELECTRICAL_TEST",
                        "title": "Route decision with unrelated electrical note",
                        "description": "Use clear evacuation route context.",
                        "supporting_rule_ids": ["RULE_ROUTE_SUPPORT", "RULE_WATER_PROHIBIT"],
                    }
                ],
                "blocked_actions": [],
                "missing_confirmations": [],
            },
            structured_incident={
                "risk_signals": ["blocked_evacuation_route"],
                "retrieval_query_terms": ["evacuation route"],
            },
            rule_matches={
                "matches": [
                    {
                        "id": "RULE_ROUTE_SUPPORT",
                        "text": "Evacuation routes should remain clear for occupants.",
                        "matched_terms": ["evacuation route"],
                    },
                    {
                        "id": "RULE_WATER_PROHIBIT",
                        "text": "Water suppression must not be used before power isolation.",
                        "matched_terms": ["water", "power isolation"],
                    },
                ]
            },
            evidence_results={"matches": []},
            graph_traces=[],
        )

        bundle = result["bundles"][0]

        self.assertNotEqual(bundle["evidence_status"], "conflicting")
        self.assertEqual(bundle["conflicting_evidence"], [])
        self.assertEqual(result["conflicting_evidence_summary"], [])

    def test_evidence_bundle_safety_boundary_is_explicit(self):
        result = build_evidence_bundles(
            agent_brain=make_agent_brain(),
            structured_incident={
                "risk_signals": ["blocked_evacuation_route", "electrical_risk"],
                "retrieval_query_terms": ["evacuation route", "electrical"],
            },
            rule_matches=make_rule_matches(),
            evidence_results=make_evidence_results(),
            graph_traces=make_graph_traces(),
        )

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

        for bundle in result["bundles"]:
            self.assertFalse(bundle["llm_used"])
            self.assertEqual(
                bundle["generation_method"],
                "deterministic_action_evidence_binding_v1",
            )
            self.assertTrue(
                any(
                    "not field execution authorization" in note
                    for note in bundle["notes"]
                )
            )

    def test_demo_output_contains_stage_bundle_count_and_coverage(self):
        demo_path = (
            REPO_ROOT
            / "scripts"
            / "demo"
            / "38_demo_graphrag_evidence_trace.py"
        )

        if not demo_path.exists():
            self.skipTest("Demo script not present yet.")

        spec = importlib.util.spec_from_file_location(
            "demo_graphrag_evidence_trace",
            demo_path,
        )
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(module)

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            rule_dir = root / "rules"
            evidence_dir = root / "evidence"
            rule_dir.mkdir()
            evidence_dir.mkdir()

            write_jsonl(
                rule_dir / "safety_constraints.jsonl",
                [
                    {
                        "constraint_id": "RULE_ROUTE_CLEAR",
                        "constraint_statement": "不得占用、堵塞、封闭疏散通道、安全出口。",
                        "source_chunk_id": "CHK_ROUTE_001",
                    }
                ],
            )
            write_jsonl(rule_dir / "stable_rules.jsonl", [])
            write_jsonl(rule_dir / "sop_templates.jsonl", [])

            write_jsonl(
                evidence_dir / "evidence_chunks.jsonl",
                [
                    {
                        "chunk_id": "CHK_ROUTE_001",
                        "text": "不得占用、堵塞、封闭疏散通道、安全出口。",
                        "source_id": "SRC_TEST",
                    }
                ],
            )
            write_jsonl(
                evidence_dir / "triples.jsonl",
                [
                    {
                        "triple_id": "TRI_ROUTE_001",
                        "subject": "单位",
                        "predicate": "不得堵塞",
                        "object": "疏散通道",
                        "source_chunk_id": "CHK_ROUTE_001",
                    }
                ],
            )

            output = module.build_demo_output(
                scenario="购物中心三楼电气间起火，浓烟较大，疑似有人被困，东侧疏散通道被堵塞。",
                rule_dir=rule_dir,
                evidence_dir=evidence_dir,
                top_k=3,
            )

            self.assertEqual(output["stage"], "graphrag_evidence_trace_v1")
            self.assertIn("candidate_action_count", output)
            self.assertIn("blocked_action_count", output)
            self.assertIn("missing_confirmation_count", output)
            self.assertIn("evidence_bundle_count", output)
            self.assertIn("citation_coverage", output)
            self.assertIn("graph_trace_count", output)
            self.assertIn("citation_audit", output)
            self.assertIn("safety_boundary", output)
            self.assertTrue(
                output["safety_boundary"][
                    "evidence_bundle_is_assistive_explanation_only"
                ]
            )
            self.assertTrue(
                output["safety_boundary"][
                    "not_real_world_execution_authorization"
                ]
            )
            self.assertGreaterEqual(output["citation_coverage"], 0.0)
            self.assertLessEqual(output["citation_coverage"], 1.0)
            self.assertGreaterEqual(output["evidence_bundle_count"], 0)
            self.assertGreaterEqual(output["graph_trace_count"], 0)


if __name__ == "__main__":
    unittest.main()
