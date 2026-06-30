from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.events.threshold_event_simulation import (  # noqa: E402
    run_event_triggered_agent_demo,
)


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []

    if isinstance(value, list):
        return value

    return [value]


def _configure_utf8_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def build_showcase_snapshots() -> list[dict[str, Any]]:
    return [
        {
            "timestamp": "2026-06-30T10:00:00+08:00",
            "building_name": "购物中心A",
            "building_type": "large_commercial_complex",
            "floor": "3F",
            "area_type": "electrical_room",
            "sensors": {
                "3F_electrical_room": {
                    "fire_detected": False,
                    "fire_type": "electrical_fire",
                    "temperature_c": 42,
                    "smoke_level": "normal",
                    "smoke_density": "normal",
                    "confidence": 0.82,
                    "is_stale": False,
                    "source": "showcase_initial_state",
                }
            },
            "equipment": {
                "power_cutoff": {
                    "status": "unknown",
                    "confidence": 0.35,
                    "is_stale": False,
                    "source": "showcase_initial_state",
                },
                "sprinkler_system": {
                    "status": "available",
                    "confidence": 0.75,
                    "is_stale": False,
                    "source": "showcase_initial_state",
                },
                "smoke_exhaust_system": {
                    "status": "available",
                    "confidence": 0.7,
                    "is_stale": False,
                    "source": "showcase_initial_state",
                },
                "respiratory_protection": {
                    "status": "required_check",
                    "confidence": 0.8,
                    "is_stale": False,
                    "source": "showcase_initial_state",
                },
            },
            "routes": {
                "east_evacuation_route": {
                    "route_id": "east_evacuation_route",
                    "route_type": "evacuation_route",
                    "direction": "east",
                    "status": "available",
                    "confidence": 0.9,
                    "is_stale": False,
                    "source": "showcase_initial_state",
                },
                "west_evacuation_route": {
                    "route_id": "west_evacuation_route",
                    "route_type": "evacuation_route",
                    "direction": "west",
                    "status": "available",
                    "confidence": 0.65,
                    "is_stale": False,
                    "source": "showcase_initial_state",
                },
            },
            "resources": {
                "medical_team": {
                    "status": "standby_required",
                    "confidence": 0.75,
                    "is_stale": False,
                    "source": "showcase_initial_state",
                }
            },
            "occupancy": {
                "occupant_zone_3F_east": {
                    "zone_id": "occupant_zone_3F_east",
                    "status": "possible",
                    "trapped_people_estimate": None,
                    "confidence": 0.65,
                    "is_stale": False,
                    "source": "showcase_initial_state",
                }
            },
        },
        {
            "timestamp": "2026-06-30T10:02:00+08:00",
            "building_name": "购物中心A",
            "building_type": "large_commercial_complex",
            "floor": "3F",
            "area_type": "electrical_room",
            "sensors": {
                "3F_electrical_room": {
                    "fire_detected": True,
                    "fire_type": "electrical_fire",
                    "temperature_c": 82,
                    "smoke_level": "high",
                    "smoke_density": "high",
                    "confidence": 0.78,
                    "is_stale": False,
                    "source": "showcase_event_state",
                }
            },
            "equipment": {
                "power_cutoff": {
                    "status": "unknown",
                    "confidence": 0.35,
                    "is_stale": False,
                    "source": "showcase_event_state",
                },
                "sprinkler_system": {
                    "status": "failed",
                    "confidence": 0.45,
                    "is_stale": False,
                    "source": "showcase_event_state",
                },
                "smoke_exhaust_system": {
                    "status": "unknown",
                    "confidence": 0.3,
                    "is_stale": True,
                    "source": "showcase_event_state",
                },
                "respiratory_protection": {
                    "status": "required_check",
                    "confidence": 0.8,
                    "is_stale": False,
                    "source": "showcase_event_state",
                },
            },
            "routes": {
                "east_evacuation_route": {
                    "route_id": "east_evacuation_route",
                    "route_type": "evacuation_route",
                    "direction": "east",
                    "status": "blocked",
                    "blocked_reason": "debris_or_storage_blockage",
                    "confidence": 0.9,
                    "is_stale": False,
                    "source": "showcase_event_state",
                },
                "west_evacuation_route": {
                    "route_id": "west_evacuation_route",
                    "route_type": "evacuation_route",
                    "direction": "west",
                    "status": "available",
                    "confidence": 0.65,
                    "is_stale": True,
                    "source": "showcase_event_state",
                },
            },
            "resources": {
                "medical_team": {
                    "status": "standby_required",
                    "confidence": 0.75,
                    "is_stale": False,
                    "source": "showcase_event_state",
                },
                "evacuation_team": {
                    "status": "dispatch_required",
                    "confidence": 0.8,
                    "is_stale": False,
                    "source": "showcase_event_state",
                },
            },
            "occupancy": {
                "occupant_zone_3F_east": {
                    "zone_id": "occupant_zone_3F_east",
                    "status": "possible",
                    "trapped_people_estimate": None,
                    "confidence": 0.65,
                    "is_stale": False,
                    "source": "showcase_event_state",
                }
            },
        },
    ]


def build_compact_showcase_output(result: dict[str, Any]) -> dict[str, Any]:
    event_simulation = _as_dict(result.get("event_simulation"))
    agent_brain = _as_dict(result.get("agent_brain"))
    safety_checker = _as_dict(result.get("safety_checker"))
    risk_assessment = _as_dict(agent_brain.get("risk_assessment"))
    operator_gate = _as_dict(safety_checker.get("operator_gate"))

    candidate_actions = _as_list(agent_brain.get("candidate_actions"))
    blocked_actions = _as_list(agent_brain.get("blocked_actions"))
    missing_confirmations = _as_list(agent_brain.get("missing_confirmations"))
    required_confirmations = _as_list(safety_checker.get("required_confirmations"))

    return {
        "stage": "dynamic_reg_showcase_v1",
        "mode": "compact_reporting_demo",
        "dynamic_reg_summary": {
            "definition": (
                "Static Rule/Evidence Graph + Dynamic Fireground State Graph "
                "+ Event Log + Risk/Hazard/Uncertainty/Confirmation Metadata"
            ),
            "node_types": [
                "Rule Node",
                "Evidence Node",
                "State Node",
                "Event Node",
                "Confirmation Node",
            ],
        },
        "event_summary": event_simulation.get("event_summary", {}),
        "risk_confidence": {
            "risk_severity_score": risk_assessment.get("risk_severity_score"),
            "risk_level": risk_assessment.get("risk_level"),
            "confidence_score": risk_assessment.get("confidence_score"),
            "confidence_level": risk_assessment.get("confidence_level"),
            "decision_gate": agent_brain.get("decision_gate"),
        },
        "risk_signals": {
            "hazard_flags": agent_brain.get(
                "hazard_flags",
                risk_assessment.get("hazard_flags", []),
            ),
            "uncertainty_flags": agent_brain.get(
                "uncertainty_flags",
                risk_assessment.get("uncertainty_flags", []),
            ),
            "all_risk_signals": agent_brain.get(
                "all_risk_signals",
                risk_assessment.get("all_risk_signals", []),
            ),
        },
        "agent_brain_counts": {
            "candidate_action_count": len(candidate_actions),
            "blocked_action_count": len(blocked_actions),
            "missing_confirmation_count": len(missing_confirmations),
        },
        "safety_checker": {
            "status": safety_checker.get("status"),
            "requires_human_confirmation": safety_checker.get(
                "requires_human_confirmation"
            ),
            "next_stage": safety_checker.get("next_stage"),
            "required_confirmation_count": len(required_confirmations),
            "operator_gate": {
                "assistive_response_status": operator_gate.get(
                    "assistive_response_status"
                ),
                "field_execution_readiness": operator_gate.get(
                    "field_execution_readiness"
                ),
                "safety_checker_role": operator_gate.get("safety_checker_role"),
                "execution_authority": operator_gate.get("execution_authority"),
                "safety_checker_authorizes_execution": operator_gate.get(
                    "safety_checker_authorizes_execution"
                ),
            },
        },
    }


def run_dynamic_reg_showcase() -> dict[str, Any]:
    result = run_event_triggered_agent_demo(
        snapshots=build_showcase_snapshots(),
        raw_input=(
            "Dynamic REG showcase: electrical fire, high smoke, blocked route, "
            "failed sprinkler, unknown equipment, and possible trapped occupants."
        ),
    )

    return build_compact_showcase_output(result)


def main() -> None:
    _configure_utf8_stdout()

    result = run_dynamic_reg_showcase()

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
