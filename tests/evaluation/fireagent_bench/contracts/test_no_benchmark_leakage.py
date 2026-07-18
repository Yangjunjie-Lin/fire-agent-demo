"""Production agent modules must not leak benchmark-only display content."""

from __future__ import annotations

from pathlib import Path

from fire_agent_demo.runtime.stages.output.composer import build_structured_briefing, render_briefing


ROOT = Path(__file__).resolve().parents[4]
AGENT_DIR = ROOT / "src" / "fire_agent_demo" / "agent"
COMPOSITION_DIR = ROOT / "src" / "fire_agent_demo" / "composition"


def test_agent_package_does_not_import_fireagent_bench():
    offenders: list[str] = []
    for path in AGENT_DIR.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "fireagent_bench" in text or "fire_agent_demo.control_planes.evaluation.fireagent_bench" in text:
            offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []


def test_composer_display_text_has_no_benchmark_summary():
    briefing = build_structured_briefing(
        canonical_input={
            "raw_input": "Basement electrical fire; power isolation unknown.",
            "normalized_text": "Basement electrical fire; power isolation unknown.",
        },
        agent_output={
            "all_risk_signals": ["electrical_risk"],
            "situation_summary": {"risk_level": "high"},
            "evidence_used": {},
            "dynamic_state_used": {},
        },
        safety_result={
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
        hitl_result={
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
        routing_plan={
            "stage": "evidence",
            "mode": "assistive",
            "selected_tools": [{"tool_id": "rule_evidence_layer", "required": True}],
            "routing_decisions": [{"decision_id": "d1", "decision": "HITL_required"}],
            "deferred_tools": [],
            "incident_features": {"electrical_risk": True},
        },
    )
    display = render_briefing(briefing, language="en")
    assert "Benchmark summary" not in display
    assert "scenario category:" not in display
    citation_ids = [
        item.get("source_id")
        for item in briefing["evidence_basis"]["references"]
    ]
    assert citation_ids == ["RULE_E1", "CHK_E1"]
    assert all(
        "supports_action_ids" in item
        for item in briefing["evidence_basis"]["references"]
    )


def test_composition_package_does_not_import_benchmark_code():
    offenders = [
        str(path.relative_to(ROOT))
        for path in COMPOSITION_DIR.rglob("*.py")
        if "fireagent_bench" in path.read_text(encoding="utf-8")
    ]
    assert offenders == []
