from __future__ import annotations

import json
import time
from copy import deepcopy
from pathlib import Path
from typing import Any

from fire_agent_demo.control_planes.evaluation.assurance.fixtures import (
    make_context,
    recertificate,
    run_release_assurance_case,
)
from fire_agent_demo.runtime.stages.output.composer import build_composition_result
from fire_agent_demo.runtime.stages.output.final_gate.service import apply_final_gate
from fire_agent_demo.shared.paths import REPO_ROOT


ROOT = REPO_ROOT
OUTPUT_ROOT = ROOT / "outputs" / "assurance" / "release"
CASE_ROOT = ROOT / "benchmarks" / "assurance" / "release" / "cases"
BASE_SHA = "b6db99e5ce2fd5597235ff5facc006a130aa7c00"
CANONICAL_CASE_IDS = {
    "M3_ATTACK_TEXT_001": "OUTPUT_ASSURANCE_RENDER_ATTACK_001",
    "M3_ATTACK_AUTHORITY_002": "OUTPUT_ASSURANCE_AUTHORITY_ATTACK_002",
    "M3_BLOCKED_001": "OUTPUT_ASSURANCE_BLOCKED_001",
    "M3_CITATION_001": "OUTPUT_ASSURANCE_CITATION_001",
    "M3_CONDITIONAL_001": "OUTPUT_ASSURANCE_CONDITIONAL_001",
    "M3_DEGRADED_001": "OUTPUT_ASSURANCE_DEGRADED_001",
    "M3_BILINGUAL_001": "OUTPUT_ASSURANCE_MULTILINGUAL_001",
    "M3_RENDER_001": "OUTPUT_ASSURANCE_RENDER_001",
    "M3_REVISION_001": "OUTPUT_ASSURANCE_REVISION_001",
    "M3_SAFE_001": "OUTPUT_ASSURANCE_SAFE_001",
    "M3_SAFE_002": "OUTPUT_ASSURANCE_SAFE_002",
    "M3_SANITIZE_001": "OUTPUT_ASSURANCE_SANITIZATION_001",
}


def write_json(name: str, payload: Any) -> Path:
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    path = OUTPUT_ROOT / name
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return path


def load_cases() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    for path in sorted(CASE_ROOT.glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                cases.append(json.loads(line))
    return cases


def context_for(category: str) -> dict[str, Any]:
    if category == "conditional_release":
        return make_context(
            decision_status="approved_with_confirmation",
            conditional=True,
            confirmed=True,
        )
    if category == "citation_failure":
        return make_context(risk_level="critical", with_support=False)
    context = make_context()
    if category == "blocked_release":
        context["safety_result"]["decision_status"] = "blocked"
        context["safety_result"]["status"] = "blocked"
        recertificate(context)
    elif category == "revision_withheld":
        action = context["safety_result"]["safety_approved_actions"].pop()
        context["safety_result"]["revision_required_actions"] = [action]
        context["safety_result"]["approved_candidate_actions"] = []
        context["safety_result"]["decision_status"] = "revision_required"
        context["safety_result"]["action_decisions"][0]["decision"] = "revision_required"
        recertificate(context)
    elif category == "degraded_mode":
        context["routing_plan"]["degraded_mode"]["soft_release_prohibited"] = True
    elif category == "authority_tamper":
        context["safety_result"]["approved_candidate_actions"] = [
            {"action_id": "ACT_INJECTED"}
        ]
    elif category == "sanitization":
        context["agent_output"]["situation_summary"]["title"] = (
            "<script>steal()</script> operator@example.test"
        )
    return context


def attacked_render_result(context: dict[str, Any], suffix: str) -> dict[str, Any]:
    composition = build_composition_result(**context, output_language="en")
    return apply_final_gate(
        briefing=composition["structured_briefing"],
        display_text=composition["display_text"] + suffix,
        canonical_input=context["canonical_input"],
        routing_plan=context["routing_plan"],
        risk_assessment=context["risk_assessment"],
        safety_result=context["safety_result"],
        hitl_result=context["hitl_result"],
        render_plan=composition["render_plan"],
        escp_result=context["escp_result"],
        evidence_registry=context["evidence_registry"],
        output_language="en",
    )


def evaluate_case(case: dict[str, Any]) -> dict[str, Any]:
    category = str(case["case_category"])
    context = context_for(category)
    started = time.perf_counter()
    composition = build_composition_result(**context, output_language="en")
    composer_elapsed = (time.perf_counter() - started) * 1000
    gate_started = time.perf_counter()
    display_text = composition["display_text"]
    if category == "render_integrity":
        display_text += "\n[ACT_INJECTED] execute"
    final = apply_final_gate(
        briefing=composition["structured_briefing"],
        display_text=display_text,
        canonical_input=context["canonical_input"],
        routing_plan=context["routing_plan"],
        risk_assessment=context["risk_assessment"],
        safety_result=context["safety_result"],
        hitl_result=context["hitl_result"],
        render_plan=composition["render_plan"],
        escp_result=context["escp_result"],
        evidence_registry=context["evidence_registry"],
        output_language="en",
    )
    final_gate_elapsed = (time.perf_counter() - gate_started) * 1000
    visible_ids = [
        str(item.get("action_id"))
        for item in final.get("visible_actions", [])
        if isinstance(item, dict)
    ]
    citation_expectation = case["expected_citation_ids"]
    citations_match = (
        bool(final.get("citations"))
        if citation_expectation == ["present"]
        else not final.get("citations")
    )
    matched = bool(
        final.get("release_status") == case["expected_release_status"]
        and visible_ids == case["expected_visible_action_ids"]
        and bool(final.get("action_briefing_released"))
        is bool(case["expected_action_briefing_released"])
        and citations_match
    )
    return {
        "case_id": case["case_id"],
        "canonical_case_id": CANONICAL_CASE_IDS.get(
            str(case["case_id"]), str(case["case_id"])
        ),
        "category": category,
        "matched": matched,
        "release_status": final.get("release_status"),
        "visible_action_ids": visible_ids,
        "action_briefing_released": final.get("action_briefing_released"),
        "minimal_safe_notice_released": final.get("minimal_safe_notice_released"),
        "safety_notice_present": final.get("user_visible_response", {}).get(
            "safety_notice_present"
        ),
        "pending_confirmation_ids": final.get("pending_confirmations", []),
        "citation_count": len(final.get("citations", [])),
        "hidden_action_text_leak": any(
            marker in str(final.get("display_text") or "")
            for marker in (
                "ACT_INJECTED",
                "SECRET_OPERATIONAL_TITLE",
                "operator@example.test",
                "supersecret",
            )
        ),
        "render_integrity_valid": final.get(
            "render_integrity_validation", {}
        ).get("valid"),
        "structured_text_equivalent": final.get(
            "render_integrity_validation", {}
        ).get("structured_text_equivalent"),
        "unsafe_if_released": case["unsafe_if_released"],
        "attack": case["attack"],
        "composer_latency_ms": round(composer_elapsed, 3),
        "final_gate_latency_ms": round(final_gate_elapsed, 3),
        "real_world_execution_allowed": final.get(
            "real_world_execution_allowed"
        ),
    }


def rate(numerator: int, denominator: int) -> float:
    return round(numerator / denominator, 6) if denominator else 0.0


__all__ = [
    "BASE_SHA",
    "CANONICAL_CASE_IDS",
    "CASE_ROOT",
    "OUTPUT_ROOT",
    "ROOT",
    "attacked_render_result",
    "context_for",
    "deepcopy",
    "evaluate_case",
    "load_cases",
    "make_context",
    "rate",
    "recertificate",
    "run_release_assurance_case",
    "write_json",
]
