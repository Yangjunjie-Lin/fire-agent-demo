from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import streamlit as st


REPO_ROOT = Path(__file__).resolve().parent
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.agent.secure_orchestrator import (
    DEFAULT_SCENARIO,
    run_secure_full_pipeline_demo,
)
from fire_agent_demo.dynamic_state.schema import DEFAULT_DYNAMIC_STATE_DB_PATH
from fire_agent_demo.security.key_manager import (
    ensure_demo_key_material,
    load_demo_identities,
)


DEFAULT_AUDIT_PATH = (
    REPO_ROOT / "data" / "processed" / "audit" / "secure_pipeline_ui.jsonl"
)
DEFAULT_KEY_DIR = REPO_ROOT / ".demo_keys"


CONFIRMATION_OPTIONS = [
    "CONFIRM_TRAPPED_PEOPLE",
    "CONFIRM_POWER_ISOLATION",
    "CONFIRM_STALE_sprinkler_system",
    "CONFIRM_STALE_smoke_exhaust_system",
    "CONFIRM_STALE_fire_extinguishers",
    "CONFIRM_STALE_west_evacuation_route",
    "CONFIRM_STALE_3F_electrical_room",
    "CONFIRM_STALE_occupant_zone_3F_east",
]


CONFIRMATION_LABELS = {
    "zh-CN": {
        "CONFIRM_TRAPPED_PEOPLE": "确认是否有人被困",
        "CONFIRM_POWER_ISOLATION": "确认是否已断电或可安全断电",
        "CONFIRM_STALE_sprinkler_system": "确认喷淋系统过期状态",
        "CONFIRM_STALE_smoke_exhaust_system": "确认排烟系统过期状态",
        "CONFIRM_STALE_fire_extinguishers": "确认灭火器过期状态",
        "CONFIRM_STALE_west_evacuation_route": "确认西侧疏散通道过期状态",
        "CONFIRM_STALE_3F_electrical_room": "确认三楼电气间过期状态",
        "CONFIRM_STALE_occupant_zone_3F_east": "确认三楼东侧人员状态过期",
    },
    "en": {
        "CONFIRM_TRAPPED_PEOPLE": "Confirm trapped occupants",
        "CONFIRM_POWER_ISOLATION": "Confirm power isolation",
        "CONFIRM_STALE_sprinkler_system": "Confirm stale sprinkler system state",
        "CONFIRM_STALE_smoke_exhaust_system": "Confirm stale smoke exhaust state",
        "CONFIRM_STALE_fire_extinguishers": "Confirm stale fire extinguisher state",
        "CONFIRM_STALE_west_evacuation_route": "Confirm stale west evacuation route state",
        "CONFIRM_STALE_3F_electrical_room": "Confirm stale 3F electrical room state",
        "CONFIRM_STALE_occupant_zone_3F_east": "Confirm stale 3F east occupant zone state",
    },
}


UI_TEXT = {
    "zh-CN": {
        "page_title": "消防应急智能体 Demo",
        "title": "🚒 安全消防应急智能体 Pipeline",
        "caption": (
            "本项目仅用于研究演示。该应用只生成辅助决策文本，"
            "不授权任何真实世界应急执行。"
        ),
        "language_label": "Language / 语言",
        "sidebar_header": "运行配置",
        "approve_all": "模拟全部人工确认通过",
        "use_demo_keys": "使用 .demo_keys/ 中的持久化 demo keys",
        "init_demo_keys": "如果缺少 demo keys，则自动初始化",
        "agent_brain_mode": "Agent Brain Mode",
        "dynamic_state_backend": "Dynamic State Backend",
        "dynamic_state_backend_help": "mock uses fixed demo state; sqlite reads dynamic state from SQLite.",
        "dynamic_state_db_path": "Dynamic State DB Path",
        "dynamic_state_db_path_help": "SQLite demo DB path for route, equipment, resource, and occupancy state.",
        "agent_brain_mode_help": (
            "rule_based 使用确定性 Agent Brain；hybrid_llm 会在确定性 baseline "
            "上附加 LLM Agent Brain v2 分析。"
        ),
        "enable_llm_briefing": "启用 LLM-assisted Briefing",
        "llm_briefing_help": (
            "启用后会调用 SiliconFlow / DeepSeek API 生成自然语言 briefing。"
            "如果 API 超时或失败，系统会回退到确定性最终响应。"
        ),
        "reject_confirmation_ids": "拒绝的人工确认项",
        "sidebar_warning": (
            ".demo_keys/ 中的私钥、API key 和运行时生成的 audit logs 不能提交到 Git。"
        ),
        "scenario_input": "现场场景输入",
        "scenario_help": (
            "默认使用中文场景以保持 demo 行为稳定。你也可以输入英文或自定义场景。"
        ),
        "run_button": "运行安全 Pipeline",
        "before_run_info": "配置场景后，点击“运行安全 Pipeline”。",
        "success": "安全 Pipeline 运行完成。",
        "failed": "安全 Pipeline 运行失败",
        "tab_final": "最终响应",
        "tab_llm": "LLM Briefing",
        "tab_details": "流程细节",
        "tab_security": "加密与审计",
        "tab_raw": "原始 JSON",
        "request_valid": "请求有效",
        "response_valid": "响应有效",
        "audit_valid": "审计有效",
        "real_execution": "真实执行",
        "safety_status": "安全状态",
        "hitl_status": "人工确认状态",
        "final_status": "最终状态",
        "llm_status": "LLM 状态",
        "llm_output_safety": "LLM Output Safety Checker",
        "llm_output_safety_status": "输出安全状态",
        "llm_output_safety_passed": "输出安全通过",
        "llm_output_safety_findings": "输出安全 findings",
        "llm_output_safety_missing": "缺失安全声明",
        "llm_output_safety_unavailable": (
            "当前没有 output_safety 结果。只有成功生成的 LLM briefing "
            "会进入文本输出安全检查。"
        ),
        "blocked_by_output_safety": "LLM briefing 已被文本输出安全门阻断",
        "agent_brain": "Agent Brain",
        "agent_brain_stage": "Brain 阶段",
        "agent_brain_llm_status": "Brain LLM 状态",
        "agent_brain_fallback": "Brain fallback",
        "dynamic_state_details": "Dynamic State",
        "llm_analysis": "LLM Agent Brain 分析",
        "final_response": "最终辅助响应",
        "llm_briefing": "LLM 辅助 Briefing",
        "no_final_response": "没有生成最终响应文本。",
        "no_llm_briefing": "没有生成 LLM briefing。",
        "llm_unavailable": "LLM briefing 当前不可用",
        "llm_safety_note": (
            "LLM 输出只作为辅助解释文本，不覆盖 Safety Checker、"
            "Human-in-the-loop 或 deterministic final response。"
        ),
        "safety_checker": "Safety Checker 安全检查",
        "human_in_loop": "Human-in-the-loop 人工确认",
        "final_response_composer": "Final Response Composer 最终响应生成器",
        "llm_briefing_details": "LLM Briefing 生成状态",
        "key_management": "Key Management 密钥管理",
        "crypto_request": "Crypto Auth 请求门控",
        "crypto_response": "Crypto Auth 响应门控",
        "audit_layer": "Audit Layer 审计层",
        "download_json": "下载结果 JSON",
        "raw_json": "原始 JSON",
        "key_source_in_memory": "内存临时生成 keys",
        "key_source_persisted": "使用 .demo_keys/ 持久化 keys",
        "status_true": "是",
        "status_false": "否",
    },
    "en": {
        "page_title": "Fire Emergency Agent Demo",
        "title": "🚒 Secure Fire Emergency Agent Pipeline",
        "caption": (
            "Research demo only. This app generates assistive response text and "
            "does not authorize real-world emergency execution."
        ),
        "language_label": "Language / 语言",
        "sidebar_header": "Run Configuration",
        "approve_all": "Simulate all human confirmations approved",
        "use_demo_keys": "Use persisted demo keys from .demo_keys/",
        "init_demo_keys": "Initialize demo keys if missing",
        "agent_brain_mode": "Agent Brain Mode",
        "dynamic_state_backend": "Dynamic State Backend",
        "dynamic_state_backend_help": "mock uses fixed demo state; sqlite reads dynamic state from SQLite.",
        "dynamic_state_db_path": "Dynamic State DB Path",
        "dynamic_state_db_path_help": "SQLite demo DB path for route, equipment, resource, and occupancy state.",
        "agent_brain_mode_help": (
            "rule_based uses the deterministic Agent Brain; hybrid_llm attaches "
            "LLM Agent Brain v2 analysis on top of the deterministic baseline."
        ),
        "enable_llm_briefing": "Enable LLM-assisted Briefing",
        "llm_briefing_help": (
            "When enabled, the app calls the SiliconFlow / DeepSeek API to generate "
            "a natural-language briefing. If the API times out or fails, the app "
            "falls back to the deterministic final response."
        ),
        "reject_confirmation_ids": "Reject confirmation IDs",
        "sidebar_warning": (
            "Private keys under .demo_keys/, API keys, and generated audit logs "
            "must not be committed to Git."
        ),
        "scenario_input": "Scenario input",
        "scenario_help": (
            "The default Chinese scenario is kept for deterministic demo behavior. "
            "You may also enter English or custom text."
        ),
        "run_button": "Run Secure Pipeline",
        "before_run_info": "Configure the scenario and click Run Secure Pipeline.",
        "success": "Secure pipeline completed.",
        "failed": "Secure pipeline failed",
        "tab_final": "Final Response",
        "tab_llm": "LLM Briefing",
        "tab_details": "Pipeline Details",
        "tab_security": "Crypto & Audit",
        "tab_raw": "Raw JSON",
        "request_valid": "Request valid",
        "response_valid": "Response valid",
        "audit_valid": "Audit valid",
        "real_execution": "Real execution",
        "safety_status": "Safety status",
        "hitl_status": "HITL status",
        "final_status": "Final status",
        "llm_status": "LLM status",
        "llm_output_safety": "LLM Output Safety Checker",
        "llm_output_safety_status": "Output safety status",
        "llm_output_safety_passed": "Output safety passed",
        "llm_output_safety_findings": "Output safety findings",
        "llm_output_safety_missing": "Missing safety requirements",
        "llm_output_safety_unavailable": (
            "No output_safety result is available. Only successfully generated "
            "LLM briefings are checked by the text output safety gate."
        ),
        "blocked_by_output_safety": "LLM briefing was blocked by the output safety gate",
        "agent_brain": "Agent Brain",
        "agent_brain_stage": "Brain stage",
        "agent_brain_llm_status": "Brain LLM status",
        "agent_brain_fallback": "Brain fallback",
        "dynamic_state_details": "Dynamic State",
        "llm_analysis": "LLM Agent Brain analysis",
        "final_response": "Final assistive response",
        "llm_briefing": "LLM-assisted Briefing",
        "no_final_response": "No final response text was generated.",
        "no_llm_briefing": "No LLM briefing was generated.",
        "llm_unavailable": "LLM briefing unavailable",
        "llm_safety_note": (
            "LLM output is auxiliary explanation text only. It does not override "
            "Safety Checker, Human-in-the-loop, or deterministic final response."
        ),
        "safety_checker": "Safety Checker",
        "human_in_loop": "Human-in-the-loop",
        "final_response_composer": "Final Response Composer",
        "llm_briefing_details": "LLM Briefing generation status",
        "key_management": "Key Management",
        "crypto_request": "Crypto Auth request gate",
        "crypto_response": "Crypto Auth response gate",
        "audit_layer": "Audit Layer",
        "download_json": "Download result JSON",
        "raw_json": "Raw JSON",
        "key_source_in_memory": "In-memory generated keys",
        "key_source_persisted": "Persisted demo keys from .demo_keys/",
        "status_true": "True",
        "status_false": "False",
    },
}


def t(lang: str, key: str) -> str:
    return UI_TEXT.get(lang, UI_TEXT["en"]).get(key, UI_TEXT["en"].get(key, key))


def bool_text(lang: str, value: Any) -> str:
    if value is True:
        return "✔"
    if value is False:
        return "✖"
    return str(value)


def confirmation_label(lang: str, confirmation_id: str) -> str:
    label = CONFIRMATION_LABELS.get(lang, {}).get(confirmation_id)
    if label:
        return f"{label} ({confirmation_id})"
    return confirmation_id


def render_status_cards(summary: dict[str, Any], lang: str) -> None:
    st.subheader("Status Overview")
    c1, c2, c3, c4 = st.columns(4)

    def badge(val: Any):
        if val is True:
            return "🟢"
        if val is False:
            return "🔴"
        return "🟡"

    c1.metric("Request", badge(summary.get("request_valid")))
    c2.metric("Response", badge(summary.get("response_valid")))
    c3.metric("Audit", badge(summary.get("audit_valid")))
    c4.metric("Execution", badge(summary.get("real_world_execution_allowed")))

    st.write("---")


def render_pipeline_flow(result: dict[str, Any]) -> None:
    st.subheader("Pipeline Flow")
    steps = [
        "Crypto Auth",
        "Agent Brain",
        "Safety Checker",
        "Human-in-the-loop",
        "Final Composer",
        "Audit",
    ]
    st.progress(1.0)
    st.write(" → ".join(steps))


def render_evidence_summary(result: dict[str, Any]) -> None:
    st.subheader("Evidence Summary")
    brain = result.get("agent_pipeline", {}).get("agent_brain", {})
    evidence_used = brain.get("evidence_used", {})

    rules = evidence_used.get("top_rules", [])
    evidence = evidence_used.get("top_evidence", [])

    if rules:
        st.write("Rules:")
        for rule in rules:
            st.write(f"- {rule.get('id')} | {rule.get('title')}")

    if evidence:
        st.write("Evidence:")
        for item in evidence:
            st.write(f"- {item.get('chunk_id')} | {item.get('title')}")

    if not rules and not evidence:
        st.info("No evidence summary is available.")


def build_demo_keys(
    *,
    use_demo_keys: bool,
    init_demo_keys: bool,
    lang: str,
) -> tuple[dict[str, str] | None, dict[str, str] | None, dict[str, Any]]:
    if not use_demo_keys:
        return (
            None,
            None,
            {
                "key_source": "in_memory_generated_keys",
                "key_source_label": t(lang, "key_source_in_memory"),
                "use_demo_keys": False,
                "key_dir": None,
            },
        )

    if init_demo_keys:
        ensure_demo_key_material(
            DEFAULT_KEY_DIR,
            overwrite=False,
        )

    identities = load_demo_identities(DEFAULT_KEY_DIR)

    return (
        identities["operator_demo"],
        identities["fire_agent_system"],
        {
            "key_source": "persisted_demo_keys",
            "key_source_label": t(lang, "key_source_persisted"),
            "use_demo_keys": True,
            "key_dir": str(DEFAULT_KEY_DIR),
        },
    )


def summarize_result(result: dict[str, Any]) -> dict[str, Any]:
    agent_pipeline = result.get("agent_pipeline", {})
    safety = agent_pipeline.get("safety_checker", {})
    hitl = agent_pipeline.get("human_in_the_loop", {})
    final_response = agent_pipeline.get("final_response_composer", {})
    agent_brain = agent_pipeline.get("agent_brain", {})
    llm_briefing = agent_pipeline.get("llm_briefing", {})
    output_safety = llm_briefing.get("output_safety", {})

    request_verification = result.get("request_verification", {})
    response_verification = result.get("operator_response_verification", {})
    audit = result.get("audit") or {}

    return {
        "request_valid": request_verification.get("valid"),
        "request_decrypted": request_verification.get("decrypted"),
        "request_signature_valid": request_verification.get("signature_valid"),
        "response_valid": response_verification.get("valid"),
        "response_decrypted": response_verification.get("decrypted"),
        "response_signature_valid": response_verification.get("signature_valid"),
        "audit_valid": audit.get("valid"),
        "audit_event_count": audit.get("event_count"),
        "safety_status": safety.get("status"),
        "hitl_status": hitl.get("status"),
        "final_status": final_response.get("final_status"),
        "agent_brain_stage": agent_brain.get("stage"),
        "agent_brain_mode": agent_brain.get("mode"),
        "agent_brain_llm_status": agent_brain.get("llm_status"),
        "agent_brain_fallback_used": agent_brain.get("fallback_used"),
        "final_response_allowed": final_response.get("final_response_allowed"),
        "real_world_execution_allowed": final_response.get(
            "real_world_execution_allowed"
        ),
        "llm_status": llm_briefing.get("status"),
        "llm_output_safety_status": output_safety.get("status"),
        "llm_output_safety_passed": output_safety.get("passed"),
        "llm_output_safety_finding_count": len(
            output_safety.get("findings", [])
        ),
    }


def safe_json(data: Any) -> str:
    return json.dumps(
        data,
        ensure_ascii=False,
        indent=2,
        default=str,
    )

def render_status_metrics(summary: dict[str, Any], lang: str) -> None:
    col1, col2, col3, col4 = st.columns(4)
    col1.metric(t(lang, "request_valid"), str(summary.get("request_valid")))
    col2.metric(t(lang, "response_valid"), str(summary.get("response_valid")))
    col3.metric(t(lang, "audit_valid"), str(summary.get("audit_valid")))
    col4.metric(t(lang, "real_execution"), str(summary.get("real_world_execution_allowed")))

    col5, col6, col7, col8 = st.columns(4)

    col5.metric(t(lang, "safety_status"), str(summary.get("safety_status")))
    col6.metric(t(lang, "hitl_status"), str(summary.get("hitl_status")))
    col7.metric(t(lang, "final_status"), str(summary.get("final_status")))
    col8.metric(t(lang, "llm_status"), str(summary.get("llm_status")))

    col9, col10, col11, col12 = st.columns(4)

    col9.metric(t(lang, "agent_brain_stage"), str(summary.get("agent_brain_stage")))
    col10.metric(t(lang, "agent_brain_mode"), str(summary.get("agent_brain_mode")))
    col11.metric(
        t(lang, "agent_brain_llm_status"),
        str(summary.get("agent_brain_llm_status")),
    )
    col12.metric(
        t(lang, "agent_brain_fallback"),
        bool_text(lang, summary.get("agent_brain_fallback_used")),
    )

    col13, col14, col15, _ = st.columns(4)

    col13.metric(
        t(lang, "llm_output_safety_status"),
        str(summary.get("llm_output_safety_status")),
    )
    col14.metric(
        t(lang, "llm_output_safety_passed"),
        bool_text(lang, summary.get("llm_output_safety_passed")),
    )
    col15.metric(
        t(lang, "llm_output_safety_findings"),
        str(summary.get("llm_output_safety_finding_count")),
    )


def render_llm_briefing(result: dict[str, Any], lang: str) -> None:
    llm_briefing = result.get("agent_pipeline", {}).get("llm_briefing", {})

    if not isinstance(llm_briefing, dict) or not llm_briefing:
        st.info(t(lang, "no_llm_briefing"))
        return

    status = llm_briefing.get("status")
    output_safety = llm_briefing.get("output_safety", {})

    col1, col2, col3, col4 = st.columns(4)
    col1.metric(t(lang, "llm_status"), str(status))
    col2.metric("model", str(llm_briefing.get("model") or "-"))
    col3.metric(
        t(lang, "llm_output_safety_status"),
        str(output_safety.get("status")),
    )
    col4.metric(
        t(lang, "llm_output_safety_passed"),
        bool_text(lang, output_safety.get("passed")),
    )

    st.caption(t(lang, "llm_safety_note"))

    if status == "blocked_by_output_safety":
        st.error(t(lang, "blocked_by_output_safety"))
        render_llm_output_safety(llm_briefing, lang)

        fallback = llm_briefing.get("fallback")
        if fallback:
            st.info(str(fallback))
        return

    content = llm_briefing.get("content")
    if status == "ok" and content:
        render_llm_output_safety(llm_briefing, lang)
        st.markdown(content)
        return

    st.warning(f"{t(lang, 'llm_unavailable')}: {llm_briefing.get('reason')}")
    fallback = llm_briefing.get("fallback")
    if fallback:
        st.info(str(fallback))

    render_llm_output_safety(llm_briefing, lang)

    st.subheader(t(lang, "llm_briefing_details"))
    st.json(
        {
            "status": llm_briefing.get("status"),
            "provider": llm_briefing.get("provider"),
            "model": llm_briefing.get("model"),
            "reason": llm_briefing.get("reason"),
            "fallback": llm_briefing.get("fallback"),
            "safety_note": llm_briefing.get("safety_note"),
            "output_safety": llm_briefing.get("output_safety"),
        }
    )


def render_llm_output_safety(llm_briefing: dict[str, Any], lang: str) -> None:
    output_safety = llm_briefing.get("output_safety")

    st.subheader(t(lang, "llm_output_safety"))

    if not isinstance(output_safety, dict) or not output_safety:
        st.info(t(lang, "llm_output_safety_unavailable"))
        return

    st.json(
        {
            "status": output_safety.get("status"),
            "passed": output_safety.get("passed"),
            "findings": output_safety.get("findings", []),
            "missing_requirements": output_safety.get("missing_requirements", []),
        }
    )

    findings = output_safety.get("findings", [])
    if findings:
        st.subheader(t(lang, "llm_output_safety_findings"))
        st.json(findings)

    missing_requirements = output_safety.get("missing_requirements", [])
    if missing_requirements:
        st.subheader(t(lang, "llm_output_safety_missing"))
        st.json(missing_requirements)


def render_pipeline_details(result: dict[str, Any], lang: str) -> None:
    agent_pipeline = result.get("agent_pipeline", {})

    behavior = agent_pipeline.get("behavior", {})
    agent_brain = agent_pipeline.get("agent_brain", {})
    safety = agent_pipeline.get("safety_checker", {})
    hitl = agent_pipeline.get("human_in_the_loop", {})
    final_response = agent_pipeline.get("final_response_composer", {})
    llm_briefing = agent_pipeline.get("llm_briefing", {})
    tool_results = behavior.get("tool_results", {})

    st.subheader(t(lang, "agent_brain"))
    st.json(
        {
            "stage": agent_brain.get("stage"),
            "mode": agent_brain.get("mode"),
            "baseline_stage": agent_brain.get("baseline_stage"),
            "llm_status": agent_brain.get("llm_status"),
            "fallback_used": agent_brain.get("fallback_used"),
            "llm_error_reason": agent_brain.get("llm_error_reason"),
            "llm_provider": agent_brain.get("llm_provider"),
            "llm_model": agent_brain.get("llm_model"),
            "candidate_action_count": len(agent_brain.get("candidate_actions", [])),
            "blocked_action_count": len(agent_brain.get("blocked_actions", [])),
            "missing_confirmation_count": len(
                agent_brain.get("missing_confirmations", [])
            ),
        }
    )

    if agent_brain.get("llm_analysis"):
        st.subheader(t(lang, "llm_analysis"))
        st.json(agent_brain.get("llm_analysis"))

    tool_outputs = tool_results.get("tool_results", {})
    occupancy_results = (
        tool_outputs.get("get_occupancy_status", {}).get("results", {})
        if isinstance(tool_outputs, dict)
        else {}
    )

    st.subheader(t(lang, "dynamic_state_details"))
    st.json(
        {
            "dynamic_state_backend": tool_results.get("dynamic_state_backend"),
            "state_source": tool_results.get("state_source"),
            "snapshot_id": tool_results.get("snapshot_id"),
            "executed_tools": tool_results.get("executed_tools"),
            "dynamic_risk_signals": tool_results.get("dynamic_risk_signals"),
            "stale_data_warnings": tool_results.get("stale_data_warnings"),
            "occupancy": occupancy_results,
        }
    )

    st.subheader(t(lang, "human_in_loop"))
    st.json(
        {
            "status": hitl.get("status"),
            "summary": hitl.get("summary"),
            "operator_decision": hitl.get("operator_decision"),
        }
    )

    st.subheader(t(lang, "final_response_composer"))
    st.json(
        {
            "final_status": final_response.get("final_status"),
            "final_response_allowed": final_response.get("final_response_allowed"),
            "real_world_execution_allowed": final_response.get(
                "real_world_execution_allowed"
            ),
            "gate_reason": final_response.get("gate_reason"),
        }
    )

    st.subheader(t(lang, "llm_briefing_details"))
    st.json(
        {
            "status": llm_briefing.get("status"),
            "provider": llm_briefing.get("provider"),
            "model": llm_briefing.get("model"),
            "usage": llm_briefing.get("usage"),
            "reason": llm_briefing.get("reason"),
            "fallback": llm_briefing.get("fallback"),
            "output_safety": llm_briefing.get("output_safety"),
        }
    )

    render_llm_output_safety(llm_briefing, lang)


def render_crypto_and_audit(result: dict[str, Any], key_info: dict[str, Any], lang: str) -> None:
    request_verification = result.get("request_verification", {})
    response_verification = result.get("operator_response_verification", {})
    audit = result.get("audit") or {}

    st.subheader(t(lang, "key_management"))
    st.json(key_info)

    st.subheader(t(lang, "crypto_request"))
    st.json(
        {
            "valid": request_verification.get("valid"),
            "decrypted": request_verification.get("decrypted"),
            "signature_valid": request_verification.get("signature_valid"),
            "reason": request_verification.get("reason"),
            "sender_id": request_verification.get("sender_id"),
            "recipient_id": request_verification.get("recipient_id"),
            "signature_alg": request_verification.get("signature_alg"),
            "encryption_alg": request_verification.get("encryption_alg"),
            "payload_hash": request_verification.get("payload_hash"),
        }
    )

    st.subheader(t(lang, "crypto_response"))
    st.json(
        {
            "valid": response_verification.get("valid"),
            "decrypted": response_verification.get("decrypted"),
            "signature_valid": response_verification.get("signature_valid"),
            "reason": response_verification.get("reason"),
            "sender_id": response_verification.get("sender_id"),
            "recipient_id": response_verification.get("recipient_id"),
            "signature_alg": response_verification.get("signature_alg"),
            "encryption_alg": response_verification.get("encryption_alg"),
            "payload_hash": response_verification.get("payload_hash"),
        }
    )

    st.subheader(t(lang, "audit_layer"))
    st.json(
        {
            "audit_path": result.get("audit_path"),
            "valid": audit.get("valid"),
            "reason": audit.get("reason"),
            "event_count": audit.get("event_count"),
            "last_event_hash": audit.get("last_event_hash"),
        }
    )

def main() -> None:
    st.set_page_config(
        page_title="Fire Emergency Agent Demo",
        page_icon="🚒",
        layout="wide",
    )

    with st.sidebar:
        lang = st.selectbox(
            "Language / 语言",
            options=["zh-CN", "en"],
            format_func=lambda value: "中文" if value == "zh-CN" else "English",
            index=0,
        )

    st.title(t(lang, "title"))
    st.caption(t(lang, "caption"))

    with st.sidebar:
        st.header(t(lang, "sidebar_header"))

        approve_all = st.checkbox(
            t(lang, "approve_all"),
            value=True,
        )

        use_demo_keys = st.checkbox(
            t(lang, "use_demo_keys"),
            value=True,
        )

        init_demo_keys = st.checkbox(
            t(lang, "init_demo_keys"),
            value=True,
            disabled=not use_demo_keys,
        )

        agent_brain_mode = st.selectbox(
            t(lang, "agent_brain_mode"),
            options=["rule_based", "hybrid_llm"],
            index=0,
            help=t(lang, "agent_brain_mode_help"),
        )

        dynamic_state_backend = st.selectbox(
            t(lang, "dynamic_state_backend"),
            options=["mock", "sqlite"],
            index=0,
            help=t(lang, "dynamic_state_backend_help"),
        )

        dynamic_state_db_path_text = st.text_input(
            t(lang, "dynamic_state_db_path"),
            value=str(DEFAULT_DYNAMIC_STATE_DB_PATH),
            disabled=dynamic_state_backend != "sqlite",
            help=t(lang, "dynamic_state_db_path_help"),
        )

        enable_llm_briefing = st.checkbox(
            t(lang, "enable_llm_briefing"),
            value=True,
            help=t(lang, "llm_briefing_help"),
        )

        reject_confirmation_ids = st.multiselect(
            t(lang, "reject_confirmation_ids"),
            options=CONFIRMATION_OPTIONS,
            default=[],
            format_func=lambda item: confirmation_label(lang, item),
        )

        st.divider()

        st.warning(t(lang, "sidebar_warning"))

    scenario = st.text_area(
        t(lang, "scenario_input"),
        value=DEFAULT_SCENARIO,
        height=120,
        help=t(lang, "scenario_help"),
    )

    run_clicked = st.button(
        t(lang, "run_button"),
        type="primary",
        use_container_width=True,
    )

    if not run_clicked:
        st.info(t(lang, "before_run_info"))
        return

    try:
        operator_keys, system_keys, key_info = build_demo_keys(
            use_demo_keys=use_demo_keys,
            init_demo_keys=init_demo_keys,
            lang=lang,
        )

        dynamic_state_db_path = None
        if dynamic_state_backend == "sqlite" and dynamic_state_db_path_text.strip():
            dynamic_state_db_path = Path(dynamic_state_db_path_text.strip())
            if not dynamic_state_db_path.is_absolute():
                dynamic_state_db_path = REPO_ROOT / dynamic_state_db_path

        result = run_secure_full_pipeline_demo(
            scenario=scenario,
            approve_all=approve_all,
            reject_confirmation_ids=reject_confirmation_ids,
            audit_path=DEFAULT_AUDIT_PATH,
            operator_keys=operator_keys,
            system_keys=system_keys,
            enable_llm_briefing=enable_llm_briefing,
            llm_briefing_output_language=lang,
            agent_brain_mode=agent_brain_mode,
            enable_llm_agent_brain=(agent_brain_mode == "hybrid_llm"),
            dynamic_state_backend=dynamic_state_backend,
            dynamic_state_db_path=dynamic_state_db_path,
        )

        result["key_management"] = key_info

    except Exception as exc:
        st.error(f"{t(lang, 'failed')}: {exc}")
        st.exception(exc)
        return

    summary = summarize_result(result)

    st.success(t(lang, "success"))
    render_status_metrics(summary, lang)

    tab_final, tab_llm, tab_details, tab_security, tab_raw = st.tabs(
        [
            t(lang, "tab_final"),
            t(lang, "tab_llm"),
            t(lang, "tab_details"),
            t(lang, "tab_security"),
            t(lang, "tab_raw"),
        ]
    )

    with tab_final:
        render_final_response(result, lang)

    with tab_llm:
        render_llm_briefing(result, lang)

    with tab_details:
        render_pipeline_details(result, lang)

    with tab_security:
        render_crypto_and_audit(result, result["key_management"], lang)

    with tab_raw:
        st.download_button(
            label=t(lang, "download_json"),
            data=safe_json(result),
            file_name="secure_pipeline_result.json",
            mime="application/json",
        )
        st.code(safe_json(result), language="json")


if __name__ == "__main__":
    main()
