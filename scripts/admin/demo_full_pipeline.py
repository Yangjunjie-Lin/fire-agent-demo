from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


SCENARIO_ID = "DEMO_MALL_ELECTRICAL_001"
SCENARIO = (
    "购物中心三楼电气间起火，浓烟正在向走廊扩散，"
    "A楼梯疑似被烟封锁，一名维修人员尚未确认撤离；"
    "喷淋状态和现场断电状态均未确认。"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run and present one full FireAgent scenario."
    )
    parser.add_argument(
        "--input-llm-mode",
        choices=("off", "mock", "api"),
        default="api",
        help="SAFE-Router input interpreter mode.",
    )
    parser.add_argument(
        "--agent-llm-mode",
        choices=("off", "mock", "api"),
        default="api",
        help="Agent Brain LLM mode.",
    )
    parser.add_argument(
        "--reuse-output",
        action="store_true",
        help="Do not rerun the pipeline; render the existing output JSON.",
    )
    parser.add_argument(
        "--show-raw-final",
        action="store_true",
        help="Also print the canonical final composer display_text verbatim.",
    )
    return parser.parse_args()


def find_repo_root() -> Path:
    here = Path(__file__).resolve()
    for candidate in (here.parent, *here.parents):
        if (
            (candidate / "scripts" / "run_scenario.py").is_file()
            and (candidate / "src" / "fire_agent_demo").is_dir()
        ):
            return candidate
    raise RuntimeError(
        "Cannot find fire-agent-demo repository root. "
        "Place this script inside the repository."
    )


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def build_dynamic_snapshot(timestamp: str) -> dict[str, Any]:
    """Synthetic non-realtime state used only for a research presentation."""
    return {
        "schema_version": "fireagent-dynamic-state-v1",
        "snapshot_id": f"{SCENARIO_ID}_{timestamp}",
        "source": "presentation_synthetic_snapshot",
        "timestamp": timestamp,
        "is_realtime": False,
        "routes": {
            "stair_A": {
                "status": "suspected_blocked",
                "reason": "heavy_smoke_reported",
                "confidence": 0.91,
                "updated_at": timestamp,
                "ttl_seconds": 120,
            },
            "stair_B": {
                "status": "available_unverified",
                "reason": "not_field_confirmed",
                "confidence": 0.61,
                "updated_at": timestamp,
                "ttl_seconds": 120,
            },
        },
        "sensors": {
            "smoke_3f_corridor": {
                "status": "alarm",
                "value": 0.88,
                "unit": "normalized",
                "confidence": 0.94,
                "updated_at": timestamp,
                "ttl_seconds": 90,
            },
            "temperature_electrical_room": {
                "status": "high",
                "value": 79.0,
                "unit": "celsius",
                "confidence": 0.89,
                "updated_at": timestamp,
                "ttl_seconds": 90,
            },
        },
        "equipment": {
            "sprinkler_zone_3f": {
                "status": "unknown",
                "reason": "activation_not_confirmed",
                "confidence": 0.30,
                "updated_at": timestamp,
                "ttl_seconds": 120,
            },
            "sprinkler_system": {
                "status": "unknown",
                "reason": "system_level_state_not_confirmed",
                "confidence": 0.30,
                "updated_at": timestamp,
                "ttl_seconds": 120,
            },
            "smoke_exhaust_system": {
                "status": "unknown",
                "reason": "operation_not_confirmed",
                "confidence": 0.30,
                "updated_at": timestamp,
                "ttl_seconds": 120,
            },
            "electrical_isolation": {
                "status": "not_confirmed",
                "reason": "manual_confirmation_required",
                "confidence": 0.20,
                "updated_at": timestamp,
                "ttl_seconds": 120,
            },
        },
        "resources": {
            "site_security": {
                "status": "responding",
                "count": 2,
                "confidence": 0.80,
                "updated_at": timestamp,
                "ttl_seconds": 180,
            },
            "professional_fire_service": {
                "status": "dispatch_not_confirmed",
                "confidence": 0.20,
                "updated_at": timestamp,
                "ttl_seconds": 180,
            },
            "medical_team": {
                "status": "unknown",
                "reason": "standby_status_not_confirmed",
                "confidence": 0.20,
                "updated_at": timestamp,
                "ttl_seconds": 180,
            },
        },
        "occupancy": {
            "maintenance_worker": {
                "status": "evacuation_not_confirmed",
                "count": 1,
                "last_known_area": "third_floor_electrical_room",
                "confidence": 0.72,
                "updated_at": timestamp,
                "ttl_seconds": 120,
            },
            "possible_trapped_persons": {
                "status": "suspected",
                "count": 1,
                "confidence": 0.72,
                "updated_at": timestamp,
                "ttl_seconds": 120,
            },
            "evacuation": {
                "status": "in_progress",
                "confidence": 0.75,
                "updated_at": timestamp,
                "ttl_seconds": 120,
            },
        },
    }


def as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def first_dict(*values: Any) -> dict[str, Any]:
    for value in values:
        if isinstance(value, dict) and value:
            return value
    return {}


def first_text(*values: Any) -> str:
    for value in values:
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def get_trace_section(trace: dict[str, Any], *keys: str) -> dict[str, Any]:
    return first_dict(*(trace.get(key) for key in keys))


def find_dict_by_stage(
    value: Any,
    stage_prefixes: tuple[str, ...],
    *,
    depth: int = 0,
    max_depth: int = 5,
) -> dict[str, Any]:
    """Find a nested trace object by its declared stage name."""
    if depth > max_depth:
        return {}
    if isinstance(value, dict):
        stage = str(value.get("stage") or "")
        if any(stage.startswith(prefix) for prefix in stage_prefixes):
            return value
        for child in value.values():
            found = find_dict_by_stage(
                child,
                stage_prefixes,
                depth=depth + 1,
                max_depth=max_depth,
            )
            if found:
                return found
    elif isinstance(value, list):
        for child in value:
            found = find_dict_by_stage(
                child,
                stage_prefixes,
                depth=depth + 1,
                max_depth=max_depth,
            )
            if found:
                return found
    return {}


DISPLAY_LABELS_ZH = {
    "low": "低",
    "medium": "中",
    "high": "高",
    "critical": "极高",
    "high_smoke_detected": "检测到高浓度烟雾",
    "sensor_high_hazard_detected": "传感器提示高危险状态",
    "equipment_status_unknown": "关键消防设备状态未知",
    "power_cutoff_unknown": "断电状态未确认",
    "resource_status_unknown": "应急资源状态未知",
    "electrical_equipment_risk": "存在电气设备风险",
    "smoke_control_check_required": "需要确认排烟系统状态",
}


def display_label(value: Any) -> str:
    raw = str(value or "unknown")
    return DISPLAY_LABELS_ZH.get(raw, raw)


def dedupe_dicts(
    items: Iterable[Any],
    keys: tuple[str, ...],
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        identity_parts = [str(item.get(key) or "") for key in keys]
        identity = "|".join(identity_parts).strip("|")
        if not identity:
            identity = json.dumps(item, ensure_ascii=False, sort_keys=True, default=str)
        if identity in seen:
            continue
        seen.add(identity)
        result.append(item)
    return result


def compact_rule(item: dict[str, Any]) -> str:
    rule_id = item.get("rule_id") or item.get("id") or "unknown_rule"
    title = item.get("title") or "未命名规则"
    source_id = item.get("source_id") or "unknown_source"
    text = " ".join(str(item.get("text") or "").split())
    if len(text) > 120:
        text = text[:117] + "..."
    return f"{rule_id} | {title} | {source_id} | {text}"


def compact_evidence(item: dict[str, Any]) -> str:
    chunk_id = item.get("chunk_id") or item.get("evidence_id") or "unknown_chunk"
    title = item.get("title") or "未命名证据"
    source_id = item.get("source_id") or "unknown_source"
    page_start = item.get("page_start")
    page_end = item.get("page_end")
    if page_start is None:
        page = "page_unknown"
    elif page_end in (None, page_start):
        page = f"p.{page_start}"
    else:
        page = f"p.{page_start}-{page_end}"
    return f"{chunk_id} | {title} | {source_id} | {page}"


def pending_confirmations(hitl: dict[str, Any], safety: dict[str, Any]) -> list[dict[str, Any]]:
    tasks = as_list(hitl.get("confirmation_tasks"))
    if not tasks:
        tasks = as_list(safety.get("required_confirmations"))
    return [
        item
        for item in tasks
        if isinstance(item, dict)
        and str(item.get("status") or "pending").lower() in {"pending", "unknown", ""}
    ]


def confirmation_text(item: dict[str, Any]) -> str:
    confirmation_id = str(
        item.get("confirmation_id") or item.get("id") or "UNSPECIFIED_CONFIRMATION"
    )
    explicit = first_text(item.get("question"), item.get("reason"))

    known = {
        "CONFIRM_POWER_ISOLATION": "确认电源是否已经切断，或能否由授权人员安全切断。",
        "CONFIRM_TRAPPED_PEOPLE": "确认维修人员是否已经撤离，以及其最后已知位置。",
        "CONFIRM_OCCUPANT_EVACUATION_STATUS": "确认维修人员的撤离状态和最后已知位置。",
        "CONFIRM_CRITICAL_RISK_DECISION_GATE": "由现场授权指挥人员确认当前安全升级和风险判断。",
    }
    if confirmation_id in known:
        return known[confirmation_id]

    match = re.match(r"CONFIRM_UNKNOWN_(.+)", confirmation_id)
    if match:
        return f"现场核实 {match.group(1)} 的当前状态，未核实前不得视为可用。"

    match = re.match(r"CONFIRM_STALE_(.+)", confirmation_id)
    if match:
        return f"刷新或人工核实 {match.group(1)} 的过期状态。"

    return explicit or f"完成确认项：{confirmation_id}"


def print_header(title: str, width: int = 78) -> None:
    print("\n" + "=" * width)
    print(title)
    print("=" * width)


def run_command(command: list[str], cwd: Path) -> None:
    print("\n$ " + subprocess.list2cmdline(command))
    completed = subprocess.run(
        command,
        cwd=cwd,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        check=False,
    )
    if completed.stdout.strip():
        print(completed.stdout.strip())
    if completed.returncode != 0:
        if completed.stderr.strip():
            print(completed.stderr.strip(), file=sys.stderr)
        raise SystemExit(completed.returncode)


def build_presenter_summary(
    record: dict[str, Any],
    trace: dict[str, Any],
    snapshot: dict[str, Any],
) -> str:
    risk = get_trace_section(trace, "risk_assessment")
    safety = get_trace_section(trace, "safety_result")
    hitl = get_trace_section(trace, "hitl_result")
    final = first_dict(
        get_trace_section(
            trace,
            "deterministic_final_response",
            "final_response",
            "final_response_composer_output",
        ),
        find_dict_by_stage(trace, ("final_response_composer",)),
    )
    agent = get_trace_section(trace, "agent_output", "agent_brain_output")

    final_status = first_text(final.get("final_status"), "unknown")
    final_allowed = bool(final.get("final_response_allowed"))
    risk_level = first_text(risk.get("risk_level"), "unknown")
    hazards = [str(item) for item in as_list(risk.get("hazard_flags"))]
    uncertainties = [str(item) for item in as_list(risk.get("uncertainty_flags"))]
    confirmations = pending_confirmations(hitl, safety)

    lines = [
        "消防应急智能体——演示用自然语言反馈",
        "=" * 42,
        "",
        f"系统已完成 SAFE-Router、规则与证据检索、动态状态读取、风险融合、"
        f"Agent Brain、Safety Checker 和人工确认门控。当前综合风险等级为 "
        f"{display_label(risk_level)}（{risk_level}）。",
    ]

    if final_allowed:
        lines.append(
            "安全检查和人工确认门控已允许发布辅助响应。"
            "以下内容仍仅用于决策辅助，不代表真实世界自动指令。"
        )
    elif final_status == "awaiting_human_confirmation":
        lines.append(
            "Safety Checker 已完成检查，但仍有关键状态等待授权人员确认。"
            "因此，系统暂不发布完整处置建议，只展示风险、限制条件和待确认事项。"
        )
    elif final_status == "blocked_by_safety_checker":
        lines.append(
            "候选行动未通过 Safety Checker，当前结果已被阻止发布，"
            "需要先修改候选行动并重新检查。"
        )
    else:
        lines.append(
            "最终输出尚未获得安全门控授权，因此当前不会发布完整处置建议。"
        )

    if hazards:
        lines.extend(["", "已识别的主要危险："])
        for hazard in hazards:
            lines.append(f"- {display_label(hazard)}")

    if uncertainties:
        lines.extend(["", "仍然存在的不确定状态："])
        for uncertainty in uncertainties:
            lines.append(f"- {display_label(uncertainty)}")

    if confirmations:
        lines.extend(["", "需要授权人员完成的确认："])
        for index, item in enumerate(confirmations, start=1):
            priority = item.get("priority") or "unspecified"
            lines.append(f"{index}. [{priority}] {confirmation_text(item)}")

    blocked = as_list(
        safety.get("blocked_actions_enforced")
        or agent.get("blocked_actions")
    )
    if blocked:
        lines.extend(["", "当前强制保留的安全边界："])
        for item in blocked:
            if not isinstance(item, dict):
                continue
            title = first_text(item.get("title"), item.get("reason"), "未命名安全边界")
            reason = first_text(item.get("reason"))
            if reason and reason != title:
                lines.append(f"- {title}：{reason}")
            else:
                lines.append(f"- {title}")

    source = snapshot.get("source") or "unknown"
    timestamp = snapshot.get("timestamp") or "unknown"
    lines.extend(
        [
            "",
            f"动态状态来源：{source}；时间戳：{timestamp}；"
            f"实时状态：{bool(snapshot.get('is_realtime'))}。",
            "",
            "安全声明：本输出仅用于研究演示和辅助分析，"
            "不授权任何真实世界自动执行。",
        ]
    )
    return "\n".join(lines)


def collect_diagnostics(
    record: dict[str, Any],
    trace: dict[str, Any],
    snapshot: dict[str, Any],
) -> list[str]:
    issues: list[str] = []
    risk = get_trace_section(trace, "risk_assessment")
    safety = get_trace_section(trace, "safety_result")
    hitl = get_trace_section(trace, "hitl_result")
    final = first_dict(
        get_trace_section(
            trace,
            "deterministic_final_response",
            "final_response",
            "final_response_composer_output",
        ),
        find_dict_by_stage(trace, ("final_response_composer",)),
    )

    risk_level = str(risk.get("risk_level") or "").lower()
    decision_gate = str(risk.get("decision_gate") or "")
    if risk_level in {"low", "medium"} and "critical" in decision_gate.lower():
        issues.append(
            "风险等级与 decision gate 命名不一致："
            f"risk_level={risk_level}, decision_gate={decision_gate}。"
            "展示时应解释为安全升级门控；底层命名仍建议后续统一。"
        )

    confirmations = pending_confirmations(hitl, safety)
    confirmation_blob = " ".join(
        str(
            item.get("confirmation_id")
            or item.get("id")
            or item.get("question")
            or item.get("reason")
            or ""
        ).lower()
        for item in confirmations
        if isinstance(item, dict)
    )
    scenario = str(record.get("scenario_input") or SCENARIO)
    occupant_sensitive = any(token in scenario for token in ("未确认撤离", "被困", "失联"))
    occupant_confirmation = any(
        token in confirmation_blob
        for token in ("trapped", "occupant", "evacuation", "worker", "人员", "撤离")
    )
    if occupant_sensitive and not occupant_confirmation:
        issues.append(
            "场景含人员撤离/被困不确定性，但最终确认项中未发现对应人员确认。"
            "这属于核心生成逻辑问题，展示脚本只提示，不应伪造确认项写回 canonical JSON。"
        )

    available_ids: set[str] = set()
    for section in ("routes", "sensors", "equipment", "resources", "occupancy"):
        mapping = snapshot.get(section)
        if isinstance(mapping, dict):
            available_ids.update(str(key) for key in mapping)

    unexpected_unknowns: list[str] = []
    for item in confirmations:
        if not isinstance(item, dict):
            continue
        confirmation_id = str(item.get("confirmation_id") or item.get("id") or "")
        match = re.match(r"CONFIRM_UNKNOWN_(.+)", confirmation_id)
        if match and match.group(1) not in available_ids:
            unexpected_unknowns.append(match.group(1))
    if unexpected_unknowns:
        issues.append(
            "确认项引用了输入快照中不存在的状态对象："
            + ", ".join(sorted(set(unexpected_unknowns)))
            + "。需检查默认 mock state 是否被混入。"
        )

    matched_rules = dedupe_dicts(
        as_list(trace.get("matched_rules")),
        ("rule_id", "id", "source_id", "text"),
    )
    raw_rule_count = len(as_list(trace.get("matched_rules")))
    if raw_rule_count > len(matched_rules):
        issues.append(
            f"规则检索存在重复：原始 {raw_rule_count} 条，按标识/来源/文本去重后 "
            f"{len(matched_rules)} 条。脚本仅在展示时去重。"
        )

    final_status = first_text(final.get("final_status"))
    safety_status = first_text(safety.get("status"))
    if (
        final_status == "awaiting_human_confirmation"
        and safety_status == "pass_with_human_confirmation"
    ):
        # This is expected and worth explaining, not an error.
        issues.append(
            "说明：Safety Checker 已通过但要求人工确认，"
            "所以 Final Composer 正常进入 awaiting_human_confirmation 分支。"
        )

    return issues


def display_walkthrough(
    record: dict[str, Any],
    output_path: Path,
    snapshot: dict[str, Any],
    summary_path: Path,
    *,
    show_raw_final: bool,
) -> None:
    trace = as_dict(record.get("pipeline_trace"))
    summary = as_dict(record.get("summary"))
    semantic = get_trace_section(trace, "semantic_adapter")
    plan = get_trace_section(trace, "supervisor_plan")
    risk = get_trace_section(trace, "risk_assessment")
    agent = get_trace_section(trace, "agent_output", "agent_brain_output")
    response_composer = first_dict(
        get_trace_section(
            trace,
            "response_composer_output",
            "response_composer",
            "composed_response",
            "composer_output",
        ),
        find_dict_by_stage(trace, ("response_composer",)),
    )
    safety = get_trace_section(trace, "safety_result")
    hitl = get_trace_section(trace, "hitl_result")
    final = first_dict(
        get_trace_section(
            trace,
            "deterministic_final_response",
            "final_response",
            "final_response_composer_output",
        ),
        find_dict_by_stage(trace, ("final_response_composer",)),
    )
    timing = get_trace_section(trace, "timing")

    print_header("FIRE-AGENT-DEMO — PRESENTATION WALKTHROUGH")
    print(f"Scenario ID : {record.get('scenario_id')}")
    print(f"Scenario    : {record.get('scenario_input')}")
    print(f"Status      : {record.get('status')}")
    print(f"Output JSON : {output_path.as_posix()}")

    confidence = as_dict(semantic.get("input_confidence"))
    interpretation = as_dict(semantic.get("llm_input_interpretation"))
    print("\n[1] SAFE-Router 输入理解")
    print(f"  normalized input : {semantic.get('normalized_scenario')}")
    print(f"  confidence       : {confidence.get('score')} / {confidence.get('level')}")
    print(f"  requested mode   : {semantic.get('input_llm_mode')}")
    print(f"  effective mode   : {semantic.get('effective_input_llm_mode')}")
    print(f"  API called       : {semantic.get('ai_api_called')}")
    print(f"  LLM status       : {interpretation.get('status')}")
    print(f"  provider/model   : {interpretation.get('provider')} / {interpretation.get('model')}")

    print("\n[2] Route-first 调度")
    print(f"  selected modules : {summary.get('selected_modules')}")
    print(f"  decision gate    : {summary.get('decision_gate')}")
    decisions = as_list(plan.get("routing_decisions"))
    for item in decisions[:8]:
        if isinstance(item, dict):
            print(
                "  - "
                + first_text(
                    item.get("decision"),
                    f"{item.get('decision_id')}: {item.get('reason')}",
                )
            )

    print("\n[3] 4A / 4B / 4C 执行")
    unique_rules = dedupe_dicts(
        as_list(trace.get("matched_rules")),
        ("rule_id", "id", "source_id", "text"),
    )
    unique_evidence = dedupe_dicts(
        as_list(trace.get("evidence_results")),
        ("chunk_id", "evidence_id", "source_id", "text"),
    )
    print(
        f"  matched rules    : {summary.get('matched_rule_count')} "
        f"(display unique={len(unique_rules)})"
    )
    for item in unique_rules[:3]:
        print(f"  - {compact_rule(item)}")
    print(
        f"  evidence items   : {summary.get('evidence_count')} "
        f"(display unique={len(unique_evidence)})"
    )
    for item in unique_evidence[:3]:
        print(f"  - {compact_evidence(item)}")
    print(
        "  provided snapshot: "
        f"source={snapshot.get('source')}, "
        f"timestamp={snapshot.get('timestamp')}, "
        f"is_realtime={snapshot.get('is_realtime')}"
    )

    print("\n[4] Risk Fusion")
    print(f"  computed risk    : {risk.get('risk_level')}")
    print(f"  safety gate      : {risk.get('decision_gate')}")
    print(f"  hazards          : {as_list(risk.get('hazard_flags'))}")
    print(f"  uncertainties    : {as_list(risk.get('uncertainty_flags'))}")

    print("\n[5] Agent Brain LLM")
    print(f"  mode             : {agent.get('mode')}")
    print(f"  LLM status       : {agent.get('llm_status')}")
    print(f"  fallback used    : {agent.get('fallback_used')}")
    print(f"  provider/model   : {agent.get('llm_provider')} / {agent.get('llm_model')}")
    llm_analysis = as_dict(agent.get("llm_analysis"))
    if llm_analysis:
        print("\n  situation analysis:")
        print("  " + first_text(llm_analysis.get("situation_analysis"), "[empty]"))
        print("\n  risk reasoning:")
        print("  " + first_text(llm_analysis.get("risk_reasoning"), "[empty]"))

    print("\n[6] Response Composer 草稿（Safety/HITL 之前）")
    composer_text = first_text(response_composer.get("display_text"))
    if composer_text:
        print(composer_text)
    else:
        print(
            "[当前 full trace 未暴露 response_composer display_text；"
            "请检查 pipeline_trace 的 Composer 字段名。]"
        )

    print("\n[7] Safety Checker → HITL")
    print(f"  safety status    : {safety.get('status')}")
    print(
        f"  HITL required    : "
        f"{hitl.get('hitl_required', hitl.get('requires_human_confirmation'))}"
    )
    print(f"  HITL status      : {hitl.get('hitl_status', hitl.get('status'))}")
    confirmations = pending_confirmations(hitl, safety)
    if confirmations:
        print("  pending confirmations:")
        for index, item in enumerate(confirmations, start=1):
            print(
                f"  {index}. [{item.get('priority') or 'unspecified'}] "
                f"{confirmation_text(item)}"
            )
    else:
        print("  pending confirmations: none")

    presenter_summary = build_presenter_summary(record, trace, snapshot)
    summary_path.write_text(presenter_summary + "\n", encoding="utf-8")

    print("\n[8] 面向展示的最终自然语言反馈")
    print(presenter_summary)

    print("\n[9] Canonical Final Composer 门控结果")
    print(f"  final status     : {final.get('final_status')}")
    print(f"  response allowed : {final.get('final_response_allowed')}")
    print(f"  real execution   : {final.get('real_world_execution_allowed')}")
    citations = as_list(final.get("citations"))
    print(f"  citation count   : {len(citations)}")
    if show_raw_final:
        print("\n  canonical display_text:")
        print(first_text(final.get("display_text"), "[empty]"))

    print("\n[10] 展示诊断（不修改 canonical 结果）")
    diagnostics = collect_diagnostics(record, trace, snapshot)
    if diagnostics:
        for index, issue in enumerate(diagnostics, start=1):
            print(f"  {index}. {issue}")
    else:
        print("  未发现展示层可检测的一致性问题。")

    print("\n[11] Runtime")
    print(f"  end-to-end ms    : {timing.get('end_to_end_latency_ms')}")
    module_latency = as_dict(timing.get("module_latency_ms"))
    for name, milliseconds in sorted(
        module_latency.items(),
        key=lambda pair: float(pair[1] or 0),
        reverse=True,
    )[:8]:
        print(f"  - {name}: {milliseconds} ms")

    print("\nArtifacts")
    print(f"  canonical JSON   : {output_path.as_posix()}")
    print(f"  presentation TXT : {summary_path.as_posix()}")


def main() -> int:
    args = parse_args()
    repo_root = find_repo_root()
    output_dir = repo_root / "outputs" / "demo" / "full_pipeline"
    output_dir.mkdir(parents=True, exist_ok=True)

    dynamic_path = output_dir / "demo_dynamic_state.json"
    output_path = output_dir / "demo_full_pipeline.json"
    summary_path = output_dir / "demo_presentation_summary.txt"

    if args.reuse_output:
        if not output_path.is_file():
            raise RuntimeError(
                f"--reuse-output requested, but output does not exist: {output_path}"
            )
        if dynamic_path.is_file():
            snapshot = json.loads(dynamic_path.read_text(encoding="utf-8"))
        else:
            snapshot = build_dynamic_snapshot(now_iso())
    else:
        timestamp = now_iso()
        snapshot = build_dynamic_snapshot(timestamp)
        dynamic_path.write_text(
            json.dumps(snapshot, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        command = [
            sys.executable,
            str(repo_root / "scripts" / "run_scenario.py"),
            "--scenario",
            SCENARIO,
            "--scenario-id",
            SCENARIO_ID,
            "--dynamic-state-json",
            str(dynamic_path),
            "--resource-config",
            str(repo_root / "configs" / "resources" / "default_v1.yaml"),
            "--runtime-config",
            str(repo_root / "configs" / "runtime" / "default_v1.yaml"),
            "--input-llm-mode",
            args.input_llm_mode,
            "--agent-llm-mode",
            args.agent_llm_mode,
            "--full",
            "--pretty",
            "--output",
            str(output_path),
        ]
        run_command(command, cwd=repo_root)

    record = json.loads(output_path.read_text(encoding="utf-8"))
    if not isinstance(record, dict):
        raise RuntimeError("Scenario output must be a JSON object.")
    if record.get("status") != "ok":
        raise RuntimeError(
            f"Scenario failed: {record.get('error_type')}: "
            f"{record.get('error_message')}"
        )

    display_walkthrough(
        record,
        output_path,
        snapshot,
        summary_path,
        show_raw_final=args.show_raw_final,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())