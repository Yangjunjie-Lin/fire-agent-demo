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
    build_offline_knowledge_foundation_result,
    build_rule_evidence_state_fusion_result,
    build_safety_hitl_llm_boundary_result,
    dump_json,
    run_online_incident_flow,
)


def edge(edge_id: str, source: str, target: str, passed: bool, summary: dict[str, object]) -> dict[str, object]:
    return {
        "edge_id": edge_id,
        "source": source,
        "target": target,
        "passed": passed,
        "summary": summary,
    }


def main() -> None:
    online_result = run_online_incident_flow(DEFAULT_SCENARIO)
    offline = build_offline_knowledge_foundation_result()
    kg = build_kg_graphrag_evidence_result()
    dynamic = build_dynamic_state_result(DEFAULT_SCENARIO, online_result=online_result)
    fusion = build_rule_evidence_state_fusion_result(DEFAULT_SCENARIO, online_result=online_result)
    safety = build_safety_hitl_llm_boundary_result(DEFAULT_SCENARIO, online_result=online_result)

    integration_edges = [
        edge(
            "offline_knowledge_to_evidence",
            "offline_knowledge_foundation",
            "kg_graphrag_evidence",
            offline["ready_for_integration"] and kg["ready_for_integration"],
            {"source_category_count": offline["output_summary"].get("source_category_count")},
        ),
        edge(
            "evidence_to_fusion",
            "kg_graphrag_evidence",
            "rule_evidence_state_fusion",
            bool(fusion["output_summary"].get("evidence_result_count")),
            {"evidence_count": fusion["output_summary"].get("evidence_result_count")},
        ),
        edge(
            "dynamic_state_to_fusion",
            "dynamic_state",
            "rule_evidence_state_fusion",
            bool(dynamic["output_summary"].get("dynamic_state_present")),
            {"dynamic_state_present": dynamic["output_summary"].get("dynamic_state_present")},
        ),
        edge(
            "fusion_to_safety",
            "rule_evidence_state_fusion",
            "safety_hitl_llm_boundary",
            bool(safety["output_summary"].get("safety_status")),
            {"risk_level": fusion["output_summary"].get("risk_level")},
        ),
        edge(
            "safety_to_hitl_briefing",
            "safety_hitl_llm_boundary",
            "llm_briefing",
            bool(safety["output_summary"].get("hitl_status")),
            {"hitl_status": safety["output_summary"].get("hitl_status")},
        ),
    ]
    failed_edges = [item["edge_id"] for item in integration_edges if not item["passed"]]
    dump_json(
        {
            "stage": "layer2_cross_module_integration_v1",
            "layer": 2,
            "integration_edges": integration_edges,
            "failed_edges": failed_edges,
            "ready_for_layer3": not failed_edges,
            **base_flags(),
        }
    )


if __name__ == "__main__":
    main()

