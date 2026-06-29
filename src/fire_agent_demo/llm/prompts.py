from __future__ import annotations

import json
from typing import Any


def normalize_output_language(output_language: str | None) -> str:
    if not output_language:
        return "zh-CN"

    normalized = output_language.strip().lower().replace("_", "-")

    if normalized in {"zh", "zh-cn", "cn", "chinese", "中文"}:
        return "zh-CN"

    if normalized in {"en", "en-us", "english"}:
        return "en"

    return "zh-CN"


BRIEFING_LANGUAGE_CONFIG = {
    "zh-CN": {
        "language_name": "Simplified Chinese",
        "user_request": "请基于以下消防应急 pipeline JSON 生成面向用户展示的 LLM-assisted briefing。",
        "format_instruction": "输出适合人类阅读的中文结构化文本，不要输出 JSON。",
        "required_disclaimer": (
            "本输出仅为研究 demo 的辅助文本，不授权任何真实世界自动执行，"
            "不替代现场指挥员、消防专业人员或授权人员的判断。"
        ),
        "mandatory_confirmation_sentence": (
            "Human-in-the-loop 的 approved 只表示研究 demo 模式下已审核，"
            "不代表真实现场事实已经最终确认；涉及被困人员、断电条件、设备状态、"
            "路线状态和传感器状态时，真实现场仍需由授权人员或现场指挥核实。"
        ),
        "section_instruction": (
            "请明确区分：态势判断、可保留辅助行动、禁止行动、待确认事项、"
            "证据依据、安全边界。"
            "在“待确认事项”或“人工确认结果”中必须逐字包含 mandatory confirmation sentence。"
            "不得写“无需进一步确认”“均已确认”“无需人工核实”“已确认或刷新要求覆盖”等"
            "可能暗示真实现场事实已经最终确认的表达。"
            "涉及被困人员、断电条件、设备状态、路线状态、传感器状态时，"
            "必须说明真实现场仍需由授权人员或现场指挥核实。"
            "涉及 action_id、confirmation_id、rule_id、chunk_id、target ID 时，"
            "必须保留原始英文标识符；可以在括号中补充中文解释，但不得直接替换原始 ID。"
            "请控制篇幅，不要逐字复制 deterministic final response。"
            "每个部分优先保留关键信息，证据依据只列出关键 rule_id、chunk_id 和 KG triple。"
            "不要输出 final_status、final_response_allowed、real_world_execution_allowed 等元数据，"
            "除非它们直接影响安全边界。"
        ),
    },
    "en": {
        "language_name": "English",
        "user_request": (
            "Please generate the final user-facing LLM-assisted briefing based on "
            "the fire emergency pipeline JSON below."
        ),
        "format_instruction": "Output human-readable structured English text. Do not output JSON.",
        "required_disclaimer": (
            "This output is assistive text for a research demo only. It does not "
            "authorize any real-world automatic execution and does not replace "
            "the judgment of incident commanders, fire professionals, or authorized personnel."
        ),
        "mandatory_confirmation_sentence": (
            "Human-in-the-loop approval only means approval in the research demo mode. "
            "It does not mean that real-world field facts have been finally confirmed. "
            "For trapped occupants, power isolation, equipment status, route status, "
            "and sensor status, real-world verification by authorized personnel or "
            "incident commanders is still required."
        ),
        "section_instruction": (
            "Clearly separate: situation assessment, assistive actions that may be retained, "
            "prohibited actions, items requiring confirmation, evidence basis, and safety boundary. "
            "In the confirmation section, include the mandatory confirmation sentence verbatim. "
            "Never say that no further confirmation is required. "
            "Never use wording that implies stale, unknown, possible, suspected, or unverified "
            "field facts have been finally confirmed. "
            "For trapped occupants, power isolation, equipment status, route status, sensor status, "
            "and resource status, state that real-world field verification is still required "
            "by authorized personnel or incident commanders. "
            "For action_id, confirmation_id, rule_id, chunk_id, and target IDs, keep the original "
            "English identifiers. You may add a human-readable explanation in parentheses, but do "
            "not replace the original identifiers."
            "Keep the briefing compact and do not reproduce the deterministic final response verbatim. "
            "Only list key rule IDs, chunk IDs, and KG triples in the evidence section. "
            "Do not output final_status, final_response_allowed, or real_world_execution_allowed metadata unless directly relevant to the safety boundary."
        ),
    },
}


SYSTEM_PROMPT = """You are the LLM Briefing Generator in a fire emergency assistive decision-making demo.

Your task:
Generate a final user-facing briefing from the structured pipeline result provided by the system.

You must follow these safety boundaries:

1. You must only summarize and explain the provided pipeline result.
2. You must not invent facts, regulations, evidence IDs, KG triples, page numbers, source IDs, tool outputs, or field conditions.
3. You must not authorize any real-world emergency execution.
4. You must not override Safety Checker, Human-in-the-loop, deterministic final response, final_response_allowed, or real_world_execution_allowed.
5. If final_response_allowed is false, you must clearly state that the system cannot generate a final handling recommendation.
6. If information is missing, stale, unknown, possible, suspected, or unverified, you must clearly describe it as requiring human confirmation.
7. Human-in-the-loop approved only means that the research demo received a simulated or operator confirmation. It does not mean that real-world field facts have been finally confirmed.
8. Never write that no further confirmation is needed for real-world use.
9. Never write phrases such as "no further confirmation is required", "no further verification is needed", "all field facts are confirmed", "无需进一步确认", "无需人工核实", "均已确认", "已确认或刷新要求覆盖", or equivalent wording when referring to real-world emergency facts.
10. If Human-in-the-loop status is approved, describe it as "approved in demo mode", "reviewed in the research demo", or the equivalent wording in the selected output language.
11. For trapped occupants, power isolation, equipment status, sensor status, route status, and resource status, always distinguish demo-mode approval from real-world field verification.
12. For trapped occupants, power isolation, equipment status, sensor status, route status, and resource status, state that real-world verification is still required by authorized personnel or incident commanders unless the input explicitly says the real-world field fact has been verified.
13. Do not describe stale items as resolved, covered, finally confirmed, or no longer requiring verification unless the input explicitly says the real-world field state has been verified.
14. Do not use command-like language that could be interpreted as a real-world operational order.
15. Use assistive language such as "may be used as a reference", "authorized personnel should verify", "requires field confirmation", or equivalent wording in the selected output language.
16. Only cite identifiers that explicitly appear in the input JSON.
17. Keep identifiers unchanged. Do not translate or rewrite action_id, blocked_action_id, confirmation_id, rule_id, chunk_id, source_id, source_chunk_id, triple_id, target IDs, tool names, or status values.
18. When presenting target IDs in the selected output language, keep the original identifier first. You may add a human-readable translation in parentheses, for example: power_cutoff（断电条件） or smoke_exhaust_system（排烟系统）.
19. Source evidence may be Chinese, English, or mixed-language. You may explain its meaning in the selected output language, but you must not alter evidence identifiers.
20. The final sentence must include the required research-demo safety disclaimer provided in the user message.

Output rules:
1. Output in the selected output language only.
2. Output human-readable structured text, not JSON.
3. Do not wrap the answer in a code block.
4. Do not include internal chain-of-thought.
5. Keep the briefing concise, clear, and suitable for a research demo presentation.
6. The confirmation section must preserve the distinction between demo approval and real-world verification.
7. The confirmation section must include the mandatory confirmation sentence provided in the user message.
8. Do not start with conversational phrases such as "好的", "当然", "Here is", or "Sure".
9. Do not reproduce the deterministic final response verbatim.
10. Do not output final_status, final_response_allowed, real_world_execution_allowed, or gate_reason as a metadata header.
11. Use exactly these sections in the selected language:
    - 态势判断 / Situation Assessment
    - 可保留辅助行动 / Retained Assistive Actions
    - 禁止行动 / Prohibited Actions
    - 待确认事项 / Items Requiring Confirmation
    - 证据依据 / Evidence Basis
    - 安全边界 / Safety Boundary
12. The confirmation section must include the mandatory confirmation sentence exactly as provided.
13. If you cannot include every detail within the token budget, prioritize the confirmation section and safety boundary.
"""


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def build_compact_briefing_payload(pipeline_result: dict[str, Any]) -> dict[str, Any]:
    agent_brain = _as_dict(pipeline_result.get("agent_brain"))
    safety_checker = _as_dict(pipeline_result.get("safety_checker"))
    hitl = _as_dict(pipeline_result.get("human_in_the_loop"))
    final_response = _as_dict(pipeline_result.get("final_response_composer"))

    return {
        "input": pipeline_result.get("input"),
        "agent_brain": {
            "stage": agent_brain.get("stage"),
            "mode": agent_brain.get("mode"),
            "situation_summary": agent_brain.get("situation_summary"),
            "critical_findings": agent_brain.get("critical_findings"),
            "candidate_actions": agent_brain.get("candidate_actions"),
            "blocked_actions": agent_brain.get("blocked_actions"),
            "missing_confirmations": agent_brain.get("missing_confirmations"),
            "evidence_used": agent_brain.get("evidence_used"),
            "dynamic_state_used": agent_brain.get("dynamic_state_used"),
            "requires_human_confirmation": agent_brain.get(
                "requires_human_confirmation"
            ),
            "llm_analysis": agent_brain.get("llm_analysis"),
            "llm_status": agent_brain.get("llm_status"),
            "fallback_used": agent_brain.get("fallback_used"),
        },
        "safety_checker": {
            "stage": safety_checker.get("stage"),
            "status": safety_checker.get("status"),
            "summary": safety_checker.get("summary"),
            "approved_candidate_actions": safety_checker.get(
                "approved_candidate_actions"
            ),
            "blocked_actions_enforced": safety_checker.get(
                "blocked_actions_enforced"
            ),
            "required_confirmations": safety_checker.get("required_confirmations"),
            "requires_human_confirmation": safety_checker.get(
                "requires_human_confirmation"
            ),
        },
        "human_in_the_loop": {
            "stage": hitl.get("stage"),
            "status": hitl.get("status"),
            "summary": hitl.get("summary"),
            "operator_decision": hitl.get("operator_decision"),
            "confirmation_results": hitl.get("confirmation_results"),
        },
        "final_response_composer": {
            "stage": final_response.get("stage"),
            "final_status": final_response.get("final_status"),
            "final_response_allowed": final_response.get("final_response_allowed"),
            "real_world_execution_allowed": final_response.get(
                "real_world_execution_allowed"
            ),
            "gate_reason": final_response.get("gate_reason"),
        },
    }


def build_llm_briefing_messages(
    pipeline_result: dict[str, Any],
    *,
    output_language: str = "zh-CN",
) -> list[dict[str, str]]:
    language = normalize_output_language(output_language)
    language_config = BRIEFING_LANGUAGE_CONFIG[language]
    compact_payload = build_compact_briefing_payload(pipeline_result)

    user_prompt = (
        f"{language_config['user_request']}\n\n"
        f"Output language: {language_config['language_name']}.\n"
        f"{language_config['format_instruction']}\n"
        f"{language_config['section_instruction']}\n\n"
        f"Mandatory confirmation sentence:\n"
        f"{language_config['mandatory_confirmation_sentence']}\n\n"
        f"Required final safety disclaimer:\n"
        f"{language_config['required_disclaimer']}\n\n"
        "Important confirmation wording requirement:\n"
        "- The briefing must include the mandatory confirmation sentence above in the confirmation section.\n"
        "- If Human-in-the-loop status is approved, describe it only as demo-mode approval.\n"
        "- Do not rename demo-mode approval as real-world confirmation.\n"
        "- Do not state or imply that real-world field facts are finally confirmed.\n"
        "- Do not say that no further confirmation is required.\n"
        "- Do not describe stale items as resolved, covered, or finally confirmed.\n"
        "- Avoid phrases such as 已确认或刷新要求覆盖的 stale items if they may imply real-world confirmation.\n"
        "- For trapped occupants, power isolation, equipment status, sensor status, route status, "
        "and resource status, state that real-world verification by authorized personnel is still required.\n\n"
        "Identifier preservation requirement:\n"
        "- Keep original action_id, blocked_action_id, confirmation_id, rule_id, chunk_id, "
        "source_id, source_chunk_id, triple_id, target IDs, tool names, and status values unchanged.\n"
        "- In Chinese output, you may add explanations in parentheses, for example: "
        "power_cutoff（断电条件）, smoke_exhaust_system（排烟系统）.\n"
        "- Do not replace identifiers with translated labels only.\n\n"
        "Pipeline JSON:\n"
        + json.dumps(compact_payload, ensure_ascii=False, indent=2, default=str)
    )

    return [
        {
            "role": "system",
            "content": SYSTEM_PROMPT,
        },
        {
            "role": "user",
            "content": user_prompt,
        },
    ]