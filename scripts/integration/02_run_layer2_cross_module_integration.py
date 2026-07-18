from __future__ import annotations

import sys
from pathlib import Path


SRC_DIR = Path(__file__).resolve().parents[2] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.shared.runtime_flags import DEFAULT_SCENARIO, base_flags
from fire_agent_demo.shared.serialization.collections import safe_dict, safe_list
from fire_agent_demo.control_planes.scenario_runner.output import dump_json
from fire_agent_demo.runtime.pipeline import run_full_pipeline


def main() -> None:
    result = run_full_pipeline(DEFAULT_SCENARIO)
    supervisor = safe_dict(result.get("supervisor_plan"))
    edges = [
        {
            "edge_id": "supervisor_routing_trace",
            "passed": bool(
                supervisor.get("stage") == "safe_router_v1"
                and safe_list(supervisor.get("selected_tools"))
                and safe_list(supervisor.get("routing_decisions"))
            ),
        },
        {"edge_id": "rules_and_evidence", "passed": bool(result.get("matched_rules") and result.get("evidence_results"))},
        {"edge_id": "state_and_fusion", "passed": bool(result.get("dynamic_state_results") and result.get("risk_assessment"))},
        {"edge_id": "fusion_and_boundary", "passed": bool(result.get("agent_output") and result.get("safety_result"))},
        {"edge_id": "boundary_and_output", "passed": bool(result.get("hitl_result") and result.get("deterministic_final_response"))},
    ]
    failed = [item["edge_id"] for item in edges if not item["passed"]]
    dump_json(
        {
            "stage": "layer2_cross_module_integration_v1",
            "layer": 2,
            "integration_edges": edges,
            "failed_edges": failed,
            "ready_for_layer3": not failed,
            **base_flags(),
        }
    )


if __name__ == "__main__":
    main()
