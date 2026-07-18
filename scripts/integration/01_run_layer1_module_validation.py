from __future__ import annotations

import sys
from pathlib import Path


SRC_DIR = Path(__file__).resolve().parents[2] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.shared.runtime_flags import DEFAULT_SCENARIO, base_flags
from fire_agent_demo.control_planes.scenario_runner.output import dump_json
from fire_agent_demo.control_planes.scenario_runner.result_views import (
    build_dynamic_state_result,
    build_kg_graphrag_evidence_result,
    build_deterministic_composer_result,
    build_rule_evidence_state_fusion_result,
    build_safe_router_result,
    build_safety_hitl_llm_boundary_result,
)
from fire_agent_demo.runtime.pipeline import run_full_pipeline
from fire_agent_demo.control_planes.resource_refresh import (
    build_offline_knowledge_foundation_result,
    build_static_knowledge_refresh_result,
)


PASSING_STATUSES = {
    "completed",
    "deterministic_briefing_used",
    "llm_fallback_or_skipped",
}


def main() -> None:
    pipeline = run_full_pipeline(DEFAULT_SCENARIO)
    module_results = [
        build_offline_knowledge_foundation_result(),
        build_static_knowledge_refresh_result(),
        build_safe_router_result(DEFAULT_SCENARIO, pipeline=pipeline),
        build_kg_graphrag_evidence_result(),
        build_dynamic_state_result(DEFAULT_SCENARIO, pipeline=pipeline),
        build_rule_evidence_state_fusion_result(DEFAULT_SCENARIO, pipeline=pipeline),
        build_safety_hitl_llm_boundary_result(DEFAULT_SCENARIO, pipeline=pipeline),
        build_deterministic_composer_result(DEFAULT_SCENARIO, pipeline=pipeline),
    ]
    failed_modules = [
        item["module_id"]
        for item in module_results
        if item.get("status") not in PASSING_STATUSES
        or not item.get("ready_for_integration")
    ]
    dump_json(
        {
            "stage": "layer1_module_validation_v1",
            "layer": 1,
            "module_results": module_results,
            "failed_modules": failed_modules,
            "ready_for_layer2": not failed_modules,
            **base_flags(),
        }
    )


if __name__ == "__main__":
    main()
