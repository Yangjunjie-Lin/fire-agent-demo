from __future__ import annotations

import json
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.assessment.risk_assessment import (  # noqa: E402
    run_risk_confidence_assessment,
)


def _configure_utf8_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def build_demo_payload() -> dict:
    return {
        "structured_incident": {
            "scenario_type": "fire_emergency",
            "incident": {
                "fire_detected": True,
                "fire_type": "electrical_fire",
                "smoke_level": "high",
                "people_status": {
                    "possible_trapped_people": True,
                    "injured_people": False,
                    "mentioned_people_count": 2,
                },
            },
            "route_status": {
                "has_blocked_route": True,
                "blocked_routes": [
                    {
                        "route_id": "east_evacuation_route",
                        "direction": "east",
                        "route_type": "evacuation_route",
                        "blocked_reason": "debris_or_storage_blockage",
                    }
                ],
            },
            "human_confirmation_required": True,
        },
        "rule_matches": {
            "stage": "rule_matcher_v1",
            "matches": [
                {
                    "id": "SAFETY_0086",
                    "kind": "safety_constraint",
                    "priority": "high",
                    "rule_type": "prohibition",
                    "source_chunk_id": "CHK_RULE_001",
                    "text": "疏散通道、安全出口应保持畅通。",
                }
            ],
        },
        "evidence_results": {
            "stage": "evidence_retriever_v3",
            "matches": [
                {
                    "chunk_id": "CHK_EVIDENCE_001",
                    "source_id": "SRC_REG_003",
                    "score": 48.0,
                    "matched_triples": [
                        {
                            "triple_id": "TRIPLE_001",
                            "text": "疏散通道 requires_status 畅通",
                            "subject": "疏散通道",
                            "relation": "requires_status",
                            "object": "畅通",
                        }
                    ],
                    "graph_paths": [
                        {
                            "via_entity": "疏散通道",
                            "relation": "requires_status",
                            "reason": "shared_kg_entity",
                        }
                    ],
                    "text": "大型商业综合体安全出口、疏散通道应保持畅通。",
                }
            ],
        },
        "tool_results": {
            "stage": "tool_runner_v3",
            "tool_results": {
                "get_route_status": {
                    "tool": "get_route_status",
                    "status": "ok",
                    "results": {
                        "east_evacuation_route": {
                            "status": "blocked",
                            "blocked_reason": "debris_or_storage_blockage",
                            "source": "incident_parser",
                            "confidence": 0.9,
                            "is_stale": False,
                        },
                        "west_evacuation_route": {
                            "status": "available",
                            "source": "mock_dynamic_state",
                            "confidence": 0.65,
                            "is_stale": True,
                        },
                    },
                },
                "get_sensor_status": {
                    "tool": "get_sensor_status",
                    "status": "ok",
                    "results": {
                        "3F_electrical_room": {
                            "status": "high",
                            "fire_detected": True,
                            "fire_type": "electrical_fire",
                            "smoke_level": "high",
                            "source": "mock_sensor_state",
                            "confidence": 0.78,
                            "is_stale": True,
                        }
                    },
                },
                "get_equipment_status": {
                    "tool": "get_equipment_status",
                    "status": "ok",
                    "results": {
                        "sprinkler_system": {
                            "status": "failed",
                            "source": "mock_dynamic_state",
                            "confidence": 0.4,
                            "is_stale": False,
                        },
                        "smoke_exhaust_system": {
                            "status": "unknown",
                            "source": "mock_dynamic_state",
                            "confidence": 0.3,
                            "is_stale": True,
                        },
                    },
                },
                "get_resource_status": {
                    "tool": "get_resource_status",
                    "status": "ok",
                    "results": {
                        "medical_team": {
                            "status": "standby_required",
                            "source": "mock_dispatch_state",
                            "confidence": 0.75,
                            "is_stale": False,
                        },
                        "evacuation_team": {
                            "status": "dispatch_required",
                            "source": "mock_dispatch_state",
                            "confidence": 0.8,
                            "is_stale": False,
                        },
                    },
                },
                "get_occupancy_status": {
                    "tool": "get_occupancy_status",
                    "status": "ok",
                    "results": {
                        "occupant_zone_3F_east": {
                            "status": "confirmed",
                            "trapped_people_estimate": 2,
                            "source": "sqlite_dynamic_state",
                            "confidence": 0.9,
                            "is_stale": False,
                        }
                    },
                },
            },
            "stale_data_warnings": [
                {
                    "tool": "get_route_status",
                    "item_id": "west_evacuation_route",
                    "source": "mock_dynamic_state",
                },
                {
                    "tool": "get_sensor_status",
                    "item_id": "3F_electrical_room",
                    "source": "mock_sensor_state",
                },
                {
                    "tool": "get_equipment_status",
                    "item_id": "smoke_exhaust_system",
                    "source": "mock_dynamic_state",
                },
            ],
            "requires_human_confirmation": True,
        },
    }


def main() -> None:
    _configure_utf8_stdout()

    result = run_risk_confidence_assessment(build_demo_payload())

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
