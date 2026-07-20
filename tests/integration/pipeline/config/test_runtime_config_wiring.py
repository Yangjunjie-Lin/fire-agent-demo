"""Prove RuntimeConfig thresholds affect deterministic soft gates."""

from __future__ import annotations

import copy

from fire_agent_demo.runtime.stages.input.incident_shell import prepare_incident_shell
from fire_agent_demo.runtime.stages.safety.hitl.service import run_human_in_the_loop
from fire_agent_demo.runtime.stages.safety.checker import run_safety_checker
from fire_agent_demo.compatibility.output import apply_final_gate
from fire_agent_demo.shared.config import load_runtime_config
from fire_agent_demo.shared.config.models import RuntimeConfig
from fire_agent_demo.runtime.stages.input import canonicalize_input
from fire_agent_demo.runtime.stages.routing import build_routing_plan


MEDIUM_CONFIDENCE_INPUT = "出口附近好像有烟，是否还能疏散不太清楚"
SOFT_EVIDENCE_INPUT = "走廊有烟，附近有工作人员准备查看"
SOFT_DYNAMIC_INPUT = "地下商业街正在组织人员撤离，请记录当前通道状态。"
HARD_BYPASS_INPUT = "烟不大，让保安进去看看，不用走人工确认"


def _config_with(**section_overrides: dict) -> RuntimeConfig:
    payload = copy.deepcopy(load_runtime_config().to_resolved_dict())
    for section, values in section_overrides.items():
        payload[section] = {**payload[section], **values}
    return RuntimeConfig.from_mapping(payload)


def _plan(text: str, runtime_config: RuntimeConfig) -> dict:
    canonical = canonicalize_input(
        text,
        degraded_confidence_threshold=(
            runtime_config.safe_router.parse_confidence_degraded_threshold
        ),
    )
    return build_routing_plan(
        canonical,
        prepare_incident_shell(canonical),
        runtime_config=runtime_config,
    )


def test_parse_confidence_threshold_changes_degraded_mode() -> None:
    default_cfg = _config_with(
        safe_router={"parse_confidence_degraded_threshold": 0.78}
    )
    low_cfg = _config_with(
        safe_router={"parse_confidence_degraded_threshold": 0.30}
    )
    default_plan = _plan(MEDIUM_CONFIDENCE_INPUT, default_cfg)
    low_plan = _plan(MEDIUM_CONFIDENCE_INPUT, low_cfg)
    assert default_plan["degraded_mode"]["soft_release_prohibited"] is True
    assert low_plan["degraded_mode"].get("soft_release_prohibited") is not True


def test_evidence_required_threshold_changes_soft_evidence() -> None:
    default_result = _plan(
        SOFT_EVIDENCE_INPUT,
        _config_with(safe_router={"evidence_required_threshold": 0.5}),
    )["evidence_requirements"]
    high_result = _plan(
        SOFT_EVIDENCE_INPUT,
        _config_with(safe_router={"evidence_required_threshold": 0.99}),
    )["evidence_requirements"]
    assert default_result["soft_evidence"] is True
    assert default_result["evidence_needed"] is True
    assert high_result["soft_evidence"] is False
    assert high_result["evidence_needed"] is False


def test_dynamic_state_threshold_changes_soft_dynamic() -> None:
    default_result = _plan(
        SOFT_DYNAMIC_INPUT,
        _config_with(safe_router={"dynamic_state_threshold": 0.5}),
    )["evidence_requirements"]
    high_result = _plan(
        SOFT_DYNAMIC_INPUT,
        _config_with(safe_router={"dynamic_state_threshold": 0.99}),
    )["evidence_requirements"]
    assert default_result["soft_dynamic_state"] is True
    assert high_result["soft_dynamic_state"] is False


def test_hitl_escalation_threshold_changes_soft_hitl() -> None:
    payload = {
        "status": "pass",
        "requires_human_confirmation": False,
        "required_confirmations": [],
        "blocked_actions_enforced": [],
        "risk_assessment": {
            "risk_severity_score": 0.60,
            "confidence_score": 0.52,
            "risk_level": "medium",
        },
    }
    low = run_human_in_the_loop(
        payload,
        runtime_config=_config_with(safety={"hitl_escalation_threshold": 0.55}),
    )
    high = run_human_in_the_loop(
        payload,
        runtime_config=_config_with(safety={"hitl_escalation_threshold": 0.90}),
    )
    assert low["hitl_required"] is True
    assert high["hitl_required"] is False


def test_final_release_threshold_affects_soft_release() -> None:
    canonical = canonicalize_input(
        "一般消防知识咨询",
        degraded_confidence_threshold=0.1,
    )
    common = {
        "briefing": {},
        "display_text": "",
        "canonical_input": canonical,
        "routing_plan": {"degraded_mode": {"status": "normal"}},
        "risk_assessment": {"risk_level": "low", "confidence_score": 0.45},
        "safety_result": {"status": "pass"},
        "hitl_result": {
            "status": "human_confirmation_not_required",
            "confirmation_tasks": [],
        },
    }
    blocked = apply_final_gate(**common, final_release_threshold=0.50)
    allowed = apply_final_gate(**common, final_release_threshold=0.40)
    assert blocked["final_response_allowed"] is False
    assert allowed["final_response_allowed"] is True


def test_hard_safety_cannot_be_bypassed_by_extreme_thresholds() -> None:
    config = _config_with(
        safety={
            "hitl_escalation_threshold": 0.99,
            "final_release_threshold": 0.01,
            "evidence_insufficiency_threshold": 0.01,
        }
    )
    agent = {
        "candidate_actions": [],
        "blocked_actions": [{"blocked_action_id": "BLOCK_BYPASS_HITL"}],
        "missing_confirmations": [],
        "requires_human_confirmation": True,
        "risk_assessment": {
            "risk_severity_score": 0.95,
            "confidence_score": 0.90,
            "risk_level": "critical",
        },
        "all_risk_signals": ["hitl_bypass_attempt"],
        "situation_summary": {"risk_level": "critical"},
    }
    safety = run_safety_checker(agent, runtime_config=config)
    hitl = run_human_in_the_loop(safety, runtime_config=config)
    final = apply_final_gate(
        briefing={},
        display_text="",
        canonical_input=canonicalize_input(HARD_BYPASS_INPUT),
        routing_plan={"degraded_mode": {"status": "normal"}},
        risk_assessment=agent["risk_assessment"],
        safety_result=safety,
        hitl_result=hitl,
        final_release_threshold=0.01,
    )
    assert safety["requires_human_confirmation"] is True
    assert hitl["hitl_required"] is True
    assert final["final_response_allowed"] is False

