from __future__ import annotations

import sys
from pathlib import Path


SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from _run_common import (
    DEFAULT_SCENARIO,
    base_flags,
    build_dynamic_state_result,
    build_kg_graphrag_evidence_result,
    build_llm_briefing_result,
    build_offline_knowledge_foundation_result,
    build_rule_evidence_state_fusion_result,
    build_safety_hitl_llm_boundary_result,
    build_static_knowledge_refresh_result,
    dump_json,
    run_online_incident_flow,
)


def main() -> None:
    online_result = run_online_incident_flow(DEFAULT_SCENARIO)
    module_results = [
        build_offline_knowledge_foundation_result(),
        build_static_knowledge_refresh_result(),
        build_kg_graphrag_evidence_result(),
        build_dynamic_state_result(DEFAULT_SCENARIO, online_result=online_result),
        build_rule_evidence_state_fusion_result(DEFAULT_SCENARIO, online_result=online_result),
        build_safety_hitl_llm_boundary_result(DEFAULT_SCENARIO, online_result=online_result),
        build_llm_briefing_result(DEFAULT_SCENARIO, online_result=online_result),
    ]
    failed_modules = [
        item["module_id"]
        for item in module_results
        if item.get("status") not in {"completed", "deterministic_briefing_used"}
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

