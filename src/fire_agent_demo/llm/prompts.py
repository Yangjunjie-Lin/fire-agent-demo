from __future__ import annotations

import json
from typing import Any


SYSTEM_PROMPT_ZH = """你是消防应急辅助决策系统中的 LLM Briefing 生成器。

你只能基于系统提供的结构化 pipeline 结果进行总结，不得编造事实。
你不能授权任何真实世界应急执行。
你不能覆盖 Safety Checker、Human-in-the-loop 或 deterministic final response 的结论。
如果 final_response_allowed 为 false，你必须明确说明当前不能生成最终处置建议。
如果信息不足，你必须明确说明“信息不足 / 需要人工确认”。
你必须遵守以下额外约束：
1. Human-in-the-loop 的 approved 只表示 demo 系统收到人工确认通过，
   不代表真实现场事实已经被最终确认。涉及被困人员、电源隔离、
   设备状态、路线状态时，必须写成“已在 demo 中通过确认 / 真实现场仍需核实”。
2. 只能引用输入 JSON 中明确出现的 rule_id、evidence_chunk_id、source_id、
   kg_triple 或 check id。不得编造新的证据编号、页码、法规条款或来源。
3. 不要使用会被理解为真实现场命令的表达。
   使用“可作为辅助参考”“建议授权人员核实”“需现场指挥确认”等表述。
4. 结尾必须包含：
   “本输出仅为研究 demo 的辅助文本，不授权任何真实世界自动执行，
   不替代现场指挥员、消防专业人员或授权人员的判断。”
输出要求：
1. 使用中文。
2. 结构清晰，适合组会 demo 展示。
3. 明确区分：态势判断、可保留辅助行动、禁止行动、待确认事项、证据依据、安全边界。
4. 不要使用命令式口吻下达真实现场命令。
5. 最后必须写明：本输出仅为研究 demo 的辅助文本，不授权真实世界执行。
"""


def build_llm_briefing_messages(pipeline_result: dict[str, Any]) -> list[dict[str, str]]:
    compact_payload = {
        "input": pipeline_result.get("input"),
        "agent_brain": {
            "situation_summary": pipeline_result.get("agent_brain", {}).get(
                "situation_summary"
            ),
            "critical_findings": pipeline_result.get("agent_brain", {}).get(
                "critical_findings"
            ),
            "candidate_actions": pipeline_result.get("agent_brain", {}).get(
                "candidate_actions"
            ),
            "blocked_actions": pipeline_result.get("agent_brain", {}).get(
                "blocked_actions"
            ),
            "evidence_used": pipeline_result.get("agent_brain", {}).get(
                "evidence_used"
            ),
            "dynamic_state_used": pipeline_result.get("agent_brain", {}).get(
                "dynamic_state_used"
            ),
        },
        "safety_checker": pipeline_result.get("safety_checker"),
        "human_in_the_loop": pipeline_result.get("human_in_the_loop"),
        "final_response_composer": pipeline_result.get("final_response_composer"),
    }

    return [
        {
            "role": "system",
            "content": SYSTEM_PROMPT_ZH,
        },
        {
            "role": "user",
            "content": (
                "请基于以下消防应急 pipeline JSON 生成 LLM-assisted briefing。"
                "不要输出 JSON，输出适合人类阅读的中文结构化文本。\n\n"
                + json.dumps(compact_payload, ensure_ascii=False, indent=2, default=str)
            ),
        },
    ]