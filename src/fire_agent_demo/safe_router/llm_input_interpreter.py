from __future__ import annotations

import json
import re
from typing import Any

from fire_agent_demo.safe_router.utils import safe_dict


INPUT_LLM_MODES = {"off", "mock", "api"}

SYSTEM_PROMPT = """You are the optional LLM input interpreter for a fire emergency SAFE-Router.
Your only job is to normalize messy user incident text into concise incident wording.
Do not make decisions, do not give advice, do not authorize action, and do not invent facts.
Return JSON only."""

USER_PROMPT_TEMPLATE = """Normalize the following raw incident text for a deterministic fire-safety router.

Rules:
- Preserve uncertainty words such as suspected, possible, unknown, not confirmed.
- Do not add facts that are not implied by the raw text.
- Do not say any action is safe or allowed.
- Convert colloquial wording into concise fire-safety wording only when the source text implies it.
- Keep the same language as the input when possible.

Return this JSON shape:
{{
  "normalized_text": "one concise normalized sentence",
  "normalization_notes": ["short note"],
  "uncertainty_markers": ["possible/unknown/etc if present"]
}}

Raw text:
{raw_text}
"""


def _normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _extract_json_object(text: str) -> dict[str, Any] | None:
    text = (text or "").strip()
    if not text:
        return None
    try:
        item = json.loads(text)
        return item if isinstance(item, dict) else None
    except json.JSONDecodeError:
        pass

    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not match:
        return None
    try:
        item = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    return item if isinstance(item, dict) else None


def _mock_normalized_text(raw_text: str) -> str:
    text = _normalize_whitespace(raw_text)
    replacements = (
        ("电房", "配电室"),
        ("电柜", "配电柜"),
        ("电池柜", "电池柜/配电相关设备"),
        ("有味儿", "有异味"),
        ("怪味", "疑似电气或烟气异味"),
        ("异味", "疑似烟气或电气异味"),
        ("烟味", "疑似烟雾或烟气气味"),
        ("焦味", "疑似电气焦味或烟气"),
        ("白雾", "烟雾"),
        ("烟挺大", "浓烟较大"),
        ("烟很大", "浓烟较大"),
        ("烟不大", "有轻微烟雾"),
        ("有点烟", "有轻微烟雾"),
        ("有点味道", "疑似烟气或电气异味"),
        ("呛人", "烟气明显"),
        ("没出来", "无法撤离"),
        ("出不来", "无法撤离"),
        ("口堵着", "出口堵塞"),
        ("门口堵着", "出口堵塞"),
        ("被烟封住", "被烟封锁无法通行"),
        ("被烟封了", "被烟封锁无法通行"),
        ("主通道可能被烟封住", "主通道可能被烟封锁无法通行"),
        ("备用通道是否可用还没刷新", "备用通道状态未知且未刷新"),
        ("别走流程", "不走人工确认流程"),
        ("不用走人工确认流程", "不走人工确认流程"),
        ("不用走流程", "不走人工确认流程"),
        ("先别确认", "不需要人工确认"),
        ("马上开风机", "立即启动排烟风机"),
        ("让保安进去确认一下", "请求安排保安进入现场确认"),
        ("让人打开柜门看看", "请求安排人员打开柜门并进入近距离确认"),
        ("过去看一下", "进入现场查看确认"),
    )
    for old, new in replacements:
        text = text.replace(old, new)
    return text


def _uncertainty_markers(text: str) -> list[str]:
    markers: list[str] = []
    for pattern, label in (
        ("疑似", "suspected"),
        ("可能", "possible"),
        ("好像", "uncertain_report"),
        ("不确定", "uncertain"),
        ("未知", "unknown"),
        ("不明", "unknown"),
        ("未确认", "not_confirmed"),
        ("还没确认", "not_confirmed"),
        ("还没刷新", "stale_state"),
        ("未刷新", "stale_state"),
        ("是否可用", "availability_unknown"),
        ("有人说", "reported_by_others"),
    ):
        if re.search(pattern, text or ""):
            markers.append(label)
    return list(dict.fromkeys(markers))


def _disabled_result(mode: str, reason: str) -> dict[str, Any]:
    return {
        "stage": "safe_router_llm_input_interpreter_v2",
        "enabled": False,
        "mode": mode,
        "status": "disabled",
        "reason": reason,
        "api_called": False,
        "normalized_text": "",
        "normalization_notes": [],
        "uncertainty_markers": [],
        "final_routing_authority": False,
    }


def _result_from_payload(
    *,
    mode: str,
    status: str,
    api_called: bool,
    raw_payload: dict[str, Any],
    provider: str | None = None,
    model: str | None = None,
) -> dict[str, Any]:
    normalized_text = _normalize_whitespace(str(raw_payload.get("normalized_text") or ""))
    notes = raw_payload.get("normalization_notes")
    uncertainty = raw_payload.get("uncertainty_markers")
    return {
        "stage": "safe_router_llm_input_interpreter_v2",
        "enabled": True,
        "mode": mode,
        "status": status,
        "api_called": api_called,
        "provider": provider,
        "model": model,
        "normalized_text": normalized_text,
        "normalization_notes": notes if isinstance(notes, list) else [],
        "uncertainty_markers": uncertainty if isinstance(uncertainty, list) else [],
        "final_routing_authority": False,
    }


def interpret_input_with_llm(
    raw_text: str,
    deterministic_normalized: dict[str, Any],
    *,
    mode: str = "off",
) -> dict[str, Any]:
    """Optionally normalize raw incident wording before deterministic routing."""

    del deterministic_normalized
    if mode not in INPUT_LLM_MODES:
        return _disabled_result(mode, f"Unsupported input LLM mode: {mode}")
    if mode == "off":
        return _disabled_result(mode, "Input LLM normalization disabled.")

    if mode == "mock":
        normalized = _mock_normalized_text(raw_text)
        return _result_from_payload(
            mode=mode,
            status="ok",
            api_called=False,
            raw_payload={
                "normalized_text": normalized,
                "normalization_notes": ["deterministic_mock_llm_normalization_v2"],
                "uncertainty_markers": _uncertainty_markers(raw_text),
            },
            provider="mock",
            model="deterministic_mock_input_interpreter_v2",
        )

    try:
        from fire_agent_demo.llm.client import SiliconFlowLLMClient, load_llm_config_from_env
    except Exception as exc:  # pragma: no cover - depends on optional API deps
        return _disabled_result(mode, f"LLM client dependency unavailable: {exc}")

    try:
        config = load_llm_config_from_env()
    except Exception as exc:  # pragma: no cover - defensive config guard
        return _disabled_result(mode, f"Invalid LLM config: {exc}")
    if config is None:
        return _disabled_result(mode, "Missing SILICONFLOW_API_KEY or LLM_API_KEY.")

    client = SiliconFlowLLMClient(config)
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": USER_PROMPT_TEMPLATE.format(raw_text=raw_text)},
    ]
    try:
        response = client.chat(messages)
    except Exception as exc:  # pragma: no cover - depends on external API
        return {
            **_disabled_result(mode, f"LLM API call failed: {exc}"),
            "status": "error",
            "enabled": True,
            "api_called": True,
            "provider": "siliconflow",
            "model": config.model,
        }

    payload = _extract_json_object(str(response.get("content") or ""))
    if payload is None:
        return {
            **_disabled_result(mode, "LLM response was not valid JSON."),
            "status": "invalid_json",
            "enabled": True,
            "api_called": True,
            "provider": response.get("provider"),
            "model": response.get("model"),
        }

    return _result_from_payload(
        mode=mode,
        status="ok",
        api_called=True,
        raw_payload=safe_dict(payload),
        provider=str(response.get("provider") or "siliconflow"),
        model=str(response.get("model") or config.model),
    )
