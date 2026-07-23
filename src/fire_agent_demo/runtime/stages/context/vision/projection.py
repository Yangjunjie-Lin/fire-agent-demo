"""Deterministic, non-authoritative text projection of observation JSON."""

from __future__ import annotations

from typing import Any, Mapping


FAILURE_REASON_ZH = {
    "model_inference_timeout": "模型推理超时",
    "vision_model_unavailable": "模型不可用",
    "image_input_validation_failed": "图片输入无效或不可读取",
    "vision_model_or_contract_error": "模型输出或数据契约错误",
    "unexpected_vision_provider_error": "视觉观察发生内部错误",
}


def _confidence(value: Any) -> str:
    return f"{float(value):.2f}" if isinstance(value, int | float) else "未知"


def build_visual_observation_summary(observation: Mapping[str, Any]) -> str:
    """Project only fields present in VisualObservationV1; never infer actions or risk."""
    status = str(observation.get("status") or "")
    raw_summary = observation.get("summary")
    summary: Mapping[str, Any] = raw_summary if isinstance(raw_summary, Mapping) else {}
    raw_assurance = observation.get("assurance")
    assurance: Mapping[str, Any] = (
        raw_assurance if isinstance(raw_assurance, Mapping) else {}
    )
    if status in {"unavailable", "invalid_input", "timeout", "model_error"}:
        reasons = assurance.get("uncertainty_reasons")
        reason = (
            str(reasons[0])
            if isinstance(reasons, list) and reasons
            else "unexpected_vision_provider_error"
        )
        label = FAILURE_REASON_ZH.get(reason, reason)
        return f"视觉观察不可用：{label}。当前不能依据该图片确认或排除火焰与烟雾。"

    clauses: list[str] = []
    fire_state = summary.get("fire_state")
    if fire_state == "detected":
        clauses.append(
            f"图像检测到 {int(summary.get('fire_detection_count') or 0)} 处火焰区域，最高置信度为 {_confidence(summary.get('max_fire_confidence'))}"
        )
    elif fire_state == "not_detected":
        clauses.append("未检测到达到配置阈值的火焰区域")
    elif fire_state == "unsupported":
        clauses.append("当前模型不支持火焰类别")
    else:
        clauses.append("当前不能依据该图片确认或排除火焰")

    smoke_state = summary.get("smoke_state")
    if smoke_state == "detected":
        clauses.append(
            f"检测到 {int(summary.get('smoke_detection_count') or 0)} 处烟雾区域，最高置信度为 {_confidence(summary.get('max_smoke_confidence'))}"
        )
    elif smoke_state == "not_detected":
        clauses.append("未检测到达到配置阈值的烟雾区域")
    elif smoke_state == "unsupported":
        clauses.append("当前模型不支持烟雾类别")
    else:
        clauses.append("当前不能依据该图片确认或排除烟雾")
    return "；".join(clauses) + "。"


__all__ = ["build_visual_observation_summary"]
