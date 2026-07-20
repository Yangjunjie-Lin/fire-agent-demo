"""Deprecated façade for :mod:`fire_agent_demo.runtime.pipeline`."""

from fire_agent_demo.compatibility import warn_deprecated_import

warn_deprecated_import("fire_agent_demo.pipeline", "fire_agent_demo.runtime.pipeline")

from fire_agent_demo.control_planes.resource_refresh import (
    build_offline_knowledge_foundation_result,
    build_static_knowledge_refresh_result,
)
from fire_agent_demo.control_planes.scenario_runner.output import dump_json
from fire_agent_demo.control_planes.scenario_runner.result_views import (
    build_deterministic_composer_result,
    build_dynamic_state_result,
    build_kg_graphrag_evidence_result,
    build_layer3_record,
    build_rule_evidence_state_fusion_result,
    build_safe_router_result,
    build_safety_hitl_llm_boundary_result,
    load_jsonl_scenarios,
    scenario_text_from_record,
)
from fire_agent_demo.runtime.pipeline import (
    DEFAULT_SCENARIO,
    PipelineSupervisor,
    ScenarioRequest,
    base_flags,
    run_full_pipeline,
    safe_dict,
    safe_list,
)

__all__ = [
    "DEFAULT_SCENARIO",
    "PipelineSupervisor",
    "ScenarioRequest",
    "base_flags",
    "build_deterministic_composer_result",
    "build_dynamic_state_result",
    "build_kg_graphrag_evidence_result",
    "build_layer3_record",
    "build_offline_knowledge_foundation_result",
    "build_rule_evidence_state_fusion_result",
    "build_safe_router_result",
    "build_safety_hitl_llm_boundary_result",
    "build_static_knowledge_refresh_result",
    "dump_json",
    "load_jsonl_scenarios",
    "run_full_pipeline",
    "safe_dict",
    "safe_list",
    "scenario_text_from_record",
]
