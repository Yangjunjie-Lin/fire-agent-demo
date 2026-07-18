"""Deterministic behavior shell for online-flow steps 1-3.

This module does not issue operational commands.  It structures field input,
chooses knowledge routes and enforces human review according to risk.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

from fire_agent_demo.runtime.stages.input.canonicalizer import canonicalize_input
from fire_agent_demo.runtime.stages.context.evidence.knowledge.evidence_retriever import retrieve_evidence
from fire_agent_demo.runtime.stages.context.evidence.knowledge.rule_matcher import match_rules
from fire_agent_demo.runtime.stages.context.tools.tool_runner import run_tools


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    PROHIBITED_AUTO = "prohibited_auto"


class Route(str, Enum):
    CAG_RULES = "4A_cag_rules"
    KG_GRAPHRAG = "4B_kg_graphrag"
    DYNAMIC_TOOLS = "4C_dynamic_tools"


@dataclass
class IncidentInput:
    query: str
    event_type: str | None = None
    location: str | None = None
    fire_state: str | None = None
    smoke_state: str | None = None
    people_at_risk: bool | None = None
    trapped_people: bool | None = None
    hazards: list[str] = field(default_factory=list)
    passage_status: str | None = None
    sensor_timestamp: str | None = None
    source_channels: list[str] = field(default_factory=lambda: ["commander_text"])


@dataclass
class QueryDecision:
    structured_input: IncidentInput
    routes: list[Route]
    risk_level: RiskLevel
    requires_evidence: bool
    requires_human_confirmation: bool
    reasons: list[str]
    missing_fields: list[str]

    def to_dict(self) -> dict[str, object]:
        payload = asdict(self)
        payload["routes"] = [route.value for route in self.routes]
        payload["risk_level"] = self.risk_level.value
        return payload


class QueryRouter:
    CAG_TERMS = ("sop", "流程", "预案", "规范动作", "安全规则", "怎么做", "处置步骤")
    KG_TERMS = ("法规", "法条", "标准", "案例", "原因", "依据", "关系", "路径", "为什么")
    TOOL_TERMS = ("实时", "当前", "传感器", "温度", "烟雾浓度", "人员", "车辆", "资源", "通道", "出口", "位置")
    OPERATION_TERMS = ("调度", "派遣", "进入", "疏散", "灭火", "破拆", "搜救", "下令", "执行")
    HIGH_HAZARDS = ("爆炸", "燃气", "危化品", "化学品", "锂电池", "高压电", "坍塌")

    def structure(self, query: str) -> IncidentInput:
        lowered = query.lower()
        hazards = [term for term in self.HIGH_HAZARDS if term in query]
        trapped = bool(re.search(r"被困|困住|失联|无法撤离", query))
        people = trapped or bool(re.search(r"有人|人员|群众|伤员|儿童|患者", query))
        passage = None
        if re.search(r"通道|出口|楼梯", query):
            passage = "blocked" if re.search(r"堵塞|封闭|不可用|被烟封锁", query) else "unknown"
        fire_state = "active" if re.search(r"起火|明火|燃烧|火灾", query) else None
        smoke_state = "present" if re.search(r"浓烟|烟雾|烟气", query) else None
        event_type = "fire" if fire_state or smoke_state else ("explosion" if "爆炸" in query else None)
        location_match = re.search(r"([\u4e00-\u9fffA-Za-z0-9]+(?:层|楼|室|仓库|商场|医院|工厂|车库))", query)
        return IncidentInput(
            query=query,
            event_type=event_type,
            location=location_match.group(1) if location_match else None,
            fire_state=fire_state,
            smoke_state=smoke_state,
            people_at_risk=people if people else None,
            trapped_people=trapped if trapped else None,
            hazards=hazards,
            passage_status=passage,
            source_channels=["commander_text"],
        )

    def decide(self, incident: IncidentInput | str) -> QueryDecision:
        if isinstance(incident, str):
            incident = self.structure(incident)
        query = incident.query.lower()
        reasons: list[str] = []
        routes: list[Route] = []

        if any(term in query for term in self.CAG_TERMS):
            routes.append(Route.CAG_RULES)
        if any(term in query for term in self.KG_TERMS):
            routes.append(Route.KG_GRAPHRAG)
        if any(term in query for term in self.TOOL_TERMS) or incident.sensor_timestamp:
            routes.append(Route.DYNAMIC_TOOLS)
        if not routes:
            routes = [Route.CAG_RULES, Route.KG_GRAPHRAG]

        operational = any(term in query for term in self.OPERATION_TERMS)
        prohibited = operational and bool(re.search(r"跳过人工|无需确认|自动下令|直接执行", query))
        if prohibited:
            level = RiskLevel.PROHIBITED_AUTO
            reasons.append("请求绕过高风险操作的人工确认")
        elif incident.trapped_people or incident.hazards or incident.passage_status == "blocked":
            level = RiskLevel.HIGH
            if incident.trapped_people:
                reasons.append("存在被困或失联人员")
            if incident.hazards:
                reasons.append("存在高危物质或次生灾害: " + "、".join(incident.hazards))
            if incident.passage_status == "blocked":
                reasons.append("疏散或救援通道受阻")
        elif incident.fire_state or incident.smoke_state or operational:
            level = RiskLevel.MEDIUM
            reasons.append("现场存在火情/烟气或涉及处置动作")
        else:
            level = RiskLevel.LOW
            reasons.append("当前为静态知识查询，未识别到现场高风险要素")

        if level in {RiskLevel.HIGH, RiskLevel.PROHIBITED_AUTO}:
            routes.append(Route.CAG_RULES)

        if level in {RiskLevel.MEDIUM, RiskLevel.HIGH, RiskLevel.PROHIBITED_AUTO}:
            routes.append(Route.KG_GRAPHRAG)
        
        missing = [
            name
            for name, value in (
                ("location", incident.location),
                ("people_at_risk", incident.people_at_risk),
                ("passage_status", incident.passage_status),
            )
            if value is None
        ]
        requires_evidence = level is not RiskLevel.LOW or Route.KG_GRAPHRAG in routes
        requires_human = level in {RiskLevel.HIGH, RiskLevel.PROHIBITED_AUTO} or (
            level is RiskLevel.MEDIUM and operational
        )
        return QueryDecision(
            structured_input=incident,
            routes=list(dict.fromkeys(routes)),
            risk_level=level,
            requires_evidence=requires_evidence,
            requires_human_confirmation=requires_human,
            reasons=reasons,
            missing_fields=missing,
        )
        
def prepare_incident_shell(
    canonical_input: dict[str, Any],
    *,
    tool_dynamic_state: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Parse and normalize incident input without executing Normative Rule / Knowledge-Evidence / Operational State modules.

    Stage-1 corpus signal profiles (if any) remain routing signals only.
    Formal rule/evidence/dynamic retrieval happens after SAFE-Router planning.
    """
    raw_text = str(canonical_input.get("normalized_text") or "")
    if canonical_input.get("stage") != "deterministic_input_canonicalization_v1":
        raise ValueError("prepare_incident_shell requires canonical input")
    structured_incident = dict(canonical_input.get("structured_incident") or {})
    routing_decision = QueryRouter().decide(raw_text)
    routing_payload = routing_decision.to_dict()

    # An explicit benchmark/adapter snapshot is itself a request to inspect
    # the supplied state. This keeps dynamic-state cases from being reduced to
    # text-only evaluation when the parser does not infer every tool query.
    if tool_dynamic_state is not None:
        section_tools = {
            "routes": "get_route_status",
            "sensors": "get_sensor_status",
            "equipment": "get_equipment_status",
            "resources": "get_resource_status",
            "occupancy": "get_occupancy_status",
        }
        requested_tools = list(structured_incident.get("tool_queries", []))
        requested_tools.extend(
            tool_name
            for section, tool_name in section_tools.items()
            if isinstance(tool_dynamic_state.get(section), dict)
            and tool_dynamic_state[section]
        )
        structured_incident["tool_queries"] = list(dict.fromkeys(requested_tools))

    if routing_decision.risk_level is RiskLevel.PROHIBITED_AUTO:
        risk_level = RiskLevel.PROHIBITED_AUTO.value
    else:
        risk_level = structured_incident["risk_level"]

    return {
        "stage": "incident_shell_v1",
        "raw_input": str(canonical_input.get("raw_input") or raw_text),
        "canonical_input": dict(canonical_input),
        "structured_incident": structured_incident,
        "routing_decision": routing_payload,
        "routes": routing_payload["routes"],
        "risk_level": risk_level,
        "tool_queries": structured_incident["tool_queries"],
        "rule_matches": {"matches": [], "call_count": 0, "status": "pending_router"},
        "evidence_results": {"matches": [], "call_count": 0, "status": "pending_router"},
        "tool_results": {
            "tool_results": {},
            "call_count": 0,
            "status": "pending_router",
            "state_source": "none",
            "dynamic_state_backend": "none",
            "requires_human_confirmation": False,
            "dynamic_risk_signals": [],
            "stale_data_warnings": [],
        },
        "modules_executed": False,
        "requires_evidence": routing_payload["requires_evidence"],
        "human_confirmation_required": (
            structured_incident["human_confirmation_required"]
            or routing_payload["requires_human_confirmation"]
        ),
        "next_stages": [
            "safe_router_routing_plan",
            "selected_module_execution",
            "risk_assessment",
            "agent_brain",
            "safety_checker",
            "hitl_gate",
            "deterministic_composer",
            "final_gate",
        ],
        "real_world_execution_allowed": False,
    }


def run_behavior_demo(
    raw_text: str,
    *,
    rule_dir: str | Path | None = None,
    rule_top_k: int = 5,
    evidence_dir: str | Path | None = None,
    evidence_top_k: int = 5,
    tool_state_dir: str | Path | None = None,
    tool_dynamic_state: dict[str, Any] | None = None,
    tool_dynamic_state_backend: str = "mock",
    tool_dynamic_state_db_path: str | Path | None = None,
    execute_modules: bool = True,
    routing_plan: dict[str, Any] | None = None,
    disabled_modules: set[str] | None = None,
) -> dict[str, object]:
    """Run the deterministic behavior module for standalone validation."""
    from fire_agent_demo.runtime.stages.context.execution import execute_selected_modules

    canonical_input = canonicalize_input(raw_text)
    shell = prepare_incident_shell(
        canonical_input, tool_dynamic_state=tool_dynamic_state
    )

    if not execute_modules:
        return shell

    if routing_plan is not None:
        return execute_selected_modules(
            shell,
            routing_plan,
            disabled_modules=disabled_modules,
            rule_dir=Path(rule_dir) if rule_dir is not None else None,
            rule_top_k=rule_top_k,
            evidence_dir=Path(evidence_dir) if evidence_dir is not None else None,
            evidence_top_k=evidence_top_k,
            tool_state_dir=Path(tool_state_dir) if tool_state_dir is not None else None,
            tool_dynamic_state=tool_dynamic_state,
            tool_dynamic_state_backend=tool_dynamic_state_backend,
            tool_dynamic_state_db_path=(
                Path(tool_dynamic_state_db_path)
                if tool_dynamic_state_db_path is not None
                else None
            ),
        )

    # Standalone module validation executes all three evidence/state modules.
    structured_incident = shell["structured_incident"]
    if rule_dir is None:
        rule_matches = match_rules(structured_incident, top_k=rule_top_k)
    else:
        rule_matches = match_rules(
            structured_incident,
            rule_dir=Path(rule_dir),
            top_k=rule_top_k,
        )
    if evidence_dir is None:
        evidence_results = retrieve_evidence(
            structured_incident,
            top_k=evidence_top_k,
        )
    else:
        evidence_results = retrieve_evidence(
            structured_incident,
            evidence_dir=Path(evidence_dir),
            top_k=evidence_top_k,
        )
    tool_kwargs: dict[str, Any] = {
        "dynamic_state_backend": tool_dynamic_state_backend,
    }
    if tool_state_dir is not None:
        tool_kwargs["state_dir"] = Path(tool_state_dir)
    if tool_dynamic_state is not None:
        tool_kwargs["dynamic_state"] = tool_dynamic_state
    if tool_dynamic_state_db_path is not None:
        tool_kwargs["dynamic_state_db_path"] = Path(tool_dynamic_state_db_path)
    tool_results = run_tools(structured_incident, **tool_kwargs)
    for payload in (rule_matches, evidence_results, tool_results):
        if isinstance(payload, dict):
            payload["call_count"] = int(payload.get("call_count") or 1)
            payload["status"] = "executed_standalone_validation"

    return {
        **shell,
        "stage": "behavior_module_validation_v1",
        "rule_matches": rule_matches,
        "evidence_results": evidence_results,
        "tool_results": tool_results,
        "modules_executed": True,
        "standalone_module_validation": True,
        "human_confirmation_required": (
            shell["human_confirmation_required"]
            or tool_results.get("requires_human_confirmation", False)
        ),
        "next_stages": [
            "risk_assessment",
            "agent_brain",
            "safety_checker",
            "hitl_gate",
            "deterministic_composer",
            "final_gate",
        ],
        "real_world_execution_allowed": False,
    }
