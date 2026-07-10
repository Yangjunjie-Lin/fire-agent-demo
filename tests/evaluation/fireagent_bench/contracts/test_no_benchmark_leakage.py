"""Production agent modules must not leak benchmark-only display content."""

from __future__ import annotations

from pathlib import Path

from fire_agent_demo.agent.final_response_composer import compose_final_response


ROOT = Path(__file__).resolve().parents[4]
AGENT_DIR = ROOT / "src" / "fire_agent_demo" / "agent"


def test_agent_package_does_not_import_fireagent_bench():
    offenders: list[str] = []
    for path in AGENT_DIR.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "fireagent_bench" in text or "fire_agent_demo.evaluation.fireagent_bench" in text:
            offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []


def test_composer_display_text_has_no_benchmark_summary():
    payload = {
        "input": "Basement electrical fire; power isolation unknown.",
        "agent_brain": {
            "all_risk_signals": ["electrical_risk"],
        },
        "safety_checker": {
            "status": "pass_with_human_confirmation",
            "approved_candidate_actions": [
                {
                    "action_id": "ACT_ELECTRICAL_POWER_CHECK",
                    "title": "Check power",
                    "supporting_rule_ids": ["RULE_E1"],
                    "supporting_evidence_chunk_ids": ["CHK_E1"],
                }
            ],
            "blocked_actions_enforced": [
                {
                    "blocked_action_id": "BLOCK_UNVERIFIED_WATER_SUPPRESSION",
                    "title": "No unverified water",
                    "reason": "Power unknown",
                }
            ],
            "required_confirmations": [],
        },
        "human_in_the_loop": {
            "status": "awaiting_human_confirmation",
            "confirmation_tasks": [
                {
                    "confirmation_id": "power_cutoff_status",
                    "status": "pending",
                    "question": "Confirm power isolation?",
                    "priority": "critical",
                }
            ],
            "operator_decision": {"final_response_allowed": False},
        },
        "response_composer": {
            "briefing": {
                "situation": {
                    "location": "basement",
                    "fire_type": "electrical_fire",
                    "risk_level": "high",
                },
                "evidence": {"rules": ["RULE_E1"], "kg_triples": []},
                "dynamic_state": {"routes": [], "stale_items": []},
            }
        },
        "supervisor_plan": {
            "stage": "evidence",
            "mode": "assistive",
            "selected_tools": [{"tool_id": "rule_evidence_layer", "required": True}],
            "routing_decisions": [{"decision_id": "d1", "decision": "HITL_required"}],
            "deferred_tools": [],
            "incident_features": {"electrical_risk": True},
        },
    }
    result = compose_final_response(payload)
    display = result["display_text"]
    assert "Benchmark summary" not in display
    assert "scenario category:" not in display
    citation_ids = [item.get("evidence_id") for item in result["citations"]]
    assert citation_ids == ["CHK_E1", "RULE_E1"]
    assert all("supports_action_ids" in item for item in result["citations"])
