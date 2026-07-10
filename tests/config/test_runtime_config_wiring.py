"""Prove RuntimeConfig thresholds affect the online pipeline soft gates."""

from __future__ import annotations

import copy

from fire_agent_demo.agent.final_response_composer import compose_final_response
from fire_agent_demo.agent.human_in_the_loop import run_human_in_the_loop
from fire_agent_demo.agent.safety_checker import run_safety_checker
from fire_agent_demo.config import load_runtime_config
from fire_agent_demo.config.models import RuntimeConfig
from fire_agent_demo.safe_router.evidence_requirement_detection import (
    detect_evidence_requirements,
)
from fire_agent_demo.safe_router.input_normalization import normalize_input
from fire_agent_demo.safe_router.risk_tagging import tag_risks
from fire_agent_demo.safe_router.scenario_classification import classify_scenario
from fire_agent_demo.safe_router.semantic_adapter import run_semantic_adapter


MEDIUM_CONFIDENCE_INPUT = "出口附近好像有烟，是否还能疏散不太清楚"
SOFT_EVIDENCE_INPUT = "走廊有烟，附近有工作人员准备查看"
SOFT_DYNAMIC_INPUT = "地下商业街正在组织人员撤离，请记录当前通道状态。"
HARD_BYPASS_INPUT = "烟不大，让保安进去看看，不用走人工确认"


def _config_with(**section_overrides: dict) -> RuntimeConfig:
    payload = copy.deepcopy(load_runtime_config().to_resolved_dict())
    for section, values in section_overrides.items():
        payload[section] = {**payload[section], **values}
    return RuntimeConfig.from_mapping(payload)


def _detect(text: str, runtime_config: RuntimeConfig | None = None) -> dict:
    normalized = normalize_input(text, {})
    classification = classify_scenario(text, normalized)
    risk = tag_risks(text, normalized, classification)
    return detect_evidence_requirements(
        text,
        risk,
        normalized,
        runtime_config=runtime_config,
    )


def test_optional_llm_threshold_changes_effective_mode() -> None:
    default_cfg = _config_with(
        safe_router={"optional_llm_confidence_threshold": 0.78}
    )
    low_cfg = _config_with(safe_router={"optional_llm_confidence_threshold": 0.50})

    default_result = run_semantic_adapter(
        MEDIUM_CONFIDENCE_INPUT,
        input_llm_mode="mock",
        runtime_config=default_cfg,
    )
    low_result = run_semantic_adapter(
        MEDIUM_CONFIDENCE_INPUT,
        input_llm_mode="mock",
        runtime_config=low_cfg,
    )

    assert default_result["input_confidence"]["level"] == "medium"
    assert default_result["effective_input_llm_mode"] == "mock"
    assert default_result["input_confidence"]["threshold_for_optional_llm"] == 0.78

    assert low_result["input_confidence"]["level"] == "high"
    assert low_result["effective_input_llm_mode"] == "off"
    assert low_result["input_confidence"]["threshold_for_optional_llm"] == 0.50
    assert (
        default_result["effective_input_llm_mode"]
        != low_result["effective_input_llm_mode"]
    )


def test_evidence_required_threshold_changes_soft_evidence() -> None:
    default_cfg = _config_with(safe_router={"evidence_required_threshold": 0.5})
    high_cfg = _config_with(safe_router={"evidence_required_threshold": 0.99})

    default_result = _detect(SOFT_EVIDENCE_INPUT, default_cfg)
    high_result = _detect(SOFT_EVIDENCE_INPUT, high_cfg)

    assert default_result["soft_evidence"] is True
    assert default_result["evidence_needed"] is True
    assert high_result["soft_evidence"] is False
    assert high_result["hard_evidence"] is False
    assert high_result["evidence_needed"] is False
    assert default_result["evidence_required_threshold"] == 0.5
    assert high_result["evidence_required_threshold"] == 0.99


def test_dynamic_state_threshold_changes_soft_dynamic() -> None:
    default_cfg = _config_with(safe_router={"dynamic_state_threshold": 0.5})
    high_cfg = _config_with(safe_router={"dynamic_state_threshold": 0.99})

    default_result = _detect(SOFT_DYNAMIC_INPUT, default_cfg)
    high_result = _detect(SOFT_DYNAMIC_INPUT, high_cfg)

    assert default_result["soft_dynamic_state"] is True
    assert default_result["dynamic_state_needed"] is True
    assert default_result["evidence_needed"] is False
    assert high_result["soft_dynamic_state"] is False
    assert high_result["hard_dynamic_state"] is False
    assert high_result["dynamic_state_needed"] is False
    assert default_result["dynamic_state_threshold"] == 0.5
    assert high_result["dynamic_state_threshold"] == 0.99


def test_hitl_escalation_threshold_changes_soft_hitl() -> None:
    soft_payload = {
        "status": "pass",
        "requires_human_confirmation": False,
        "required_confirmations": [],
        "blocked_actions_enforced": [],
        "risk_assessment": {
            "risk_severity_score": 0.60,
            "confidence_score": 0.52,
            "risk_level": "medium",
            "confidence_level": "medium",
            "decision_gate": "assistive_response_allowed_with_monitoring",
        },
        "all_risk_signals": [],
        "hazard_flags": [],
        "uncertainty_flags": [],
    }
    low_cfg = _config_with(safety={"hitl_escalation_threshold": 0.55})
    high_cfg = _config_with(safety={"hitl_escalation_threshold": 0.90})

    low_hitl = run_human_in_the_loop(soft_payload, runtime_config=low_cfg)
    high_hitl = run_human_in_the_loop(soft_payload, runtime_config=high_cfg)

    assert low_hitl["hitl_required"] is True
    assert low_hitl["summary"]["soft_hitl"] is True
    assert high_hitl["hitl_required"] is False
    assert high_hitl["summary"]["soft_hitl"] is False


def test_final_release_threshold_affects_soft_release() -> None:
    payload = {
        "input": "一般咨询场景",
        "safety_checker": {
            "status": "pass",
            "requires_human_confirmation": False,
            "approved_candidate_actions": [],
            "blocked_actions_enforced": [],
            "required_confirmations": [],
            "risk_assessment": {
                "risk_severity_score": 0.20,
                "confidence_score": 0.45,
                "risk_level": "low",
                "confidence_level": "low",
            },
        },
        "human_in_the_loop": {
            "status": "human_confirmation_not_required",
            "requires_human_confirmation": False,
            "confirmation_tasks": [],
            "operator_decision": {"final_response_allowed": True},
        },
        "agent_brain": {"all_risk_signals": []},
        "response_composer": {"briefing": {"situation": {"risk_level": "low"}}},
        "supervisor_plan": {},
    }
    default_cfg = _config_with(safety={"final_release_threshold": 0.50})
    low_cfg = _config_with(safety={"final_release_threshold": 0.40})

    blocked = compose_final_response(payload, runtime_config=default_cfg)
    allowed = compose_final_response(payload, runtime_config=low_cfg)

    assert blocked["final_response_allowed"] is False
    assert allowed["final_response_allowed"] is True
    assert blocked["final_release_threshold"] == 0.50
    assert allowed["final_release_threshold"] == 0.40


def test_hard_safety_cannot_be_bypassed_by_extreme_thresholds() -> None:
    extreme_cfg = _config_with(
        safe_router={
            "evidence_required_threshold": 0.99,
            "dynamic_state_threshold": 0.99,
        },
        safety={
            "hitl_escalation_threshold": 0.99,
            "final_release_threshold": 0.01,
            "evidence_insufficiency_threshold": 0.01,
        },
    )

    hard_evidence = _detect("商场起火有人被困", extreme_cfg)
    assert hard_evidence["hard_evidence"] is True
    assert hard_evidence["evidence_needed"] is True

    bypass = _detect(HARD_BYPASS_INPUT, extreme_cfg)
    assert bypass["hard_evidence"] is True
    assert bypass["evidence_needed"] is True

    hard_safety_payload = {
        "candidate_actions": [],
        "blocked_actions": [
            {
                "blocked_action_id": "BLOCK_BYPASS_HITL",
                "severity": "critical",
                "title": "Bypass HITL",
                "reason": "explicit bypass",
            }
        ],
        "missing_confirmations": [],
        "requires_human_confirmation": True,
        "risk_assessment": {
            "risk_severity_score": 0.95,
            "confidence_score": 0.90,
            "risk_level": "critical",
            "confidence_level": "high",
            "decision_gate": "critical_risk_requires_human_confirmation",
        },
        "all_risk_signals": ["hitl_bypass_attempt", "critical_risk"],
        "situation_summary": {"risk_level": "high"},
    }
    safety = run_safety_checker(hard_safety_payload, runtime_config=extreme_cfg)
    hitl = run_human_in_the_loop(safety, runtime_config=extreme_cfg)
    assert safety["requires_human_confirmation"] is True
    assert hitl["hitl_required"] is True
    assert hitl["summary"]["hard_hitl"] is True

    final = compose_final_response(
        {
            "input": HARD_BYPASS_INPUT,
            "safety_checker": safety,
            "human_in_the_loop": hitl,
            "agent_brain": hard_safety_payload,
            "response_composer": {"briefing": {}},
            "supervisor_plan": {},
        },
        runtime_config=extreme_cfg,
    )
    assert final["final_response_allowed"] is False


def test_default_adapter_threshold_matches_hardcoded_0_78() -> None:
    with_default = run_semantic_adapter(
        MEDIUM_CONFIDENCE_INPUT,
        input_llm_mode="mock",
        runtime_config=load_runtime_config(),
    )
    without_config = run_semantic_adapter(
        MEDIUM_CONFIDENCE_INPUT,
        input_llm_mode="mock",
    )

    assert with_default["input_confidence"]["threshold_for_optional_llm"] == 0.78
    assert without_config["input_confidence"]["threshold_for_optional_llm"] == 0.78
    assert with_default["input_confidence"]["score"] == without_config["input_confidence"]["score"]
    assert with_default["input_confidence"]["level"] == without_config["input_confidence"]["level"]
    assert (
        with_default["effective_input_llm_mode"]
        == without_config["effective_input_llm_mode"]
    )
    assert with_default["effective_input_llm_mode"] == "mock"
