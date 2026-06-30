from __future__ import annotations

import json
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.events.threshold_event_simulation import (  # noqa: E402
    run_event_triggered_agent_demo,
)


def _configure_utf8_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def build_demo_snapshots() -> list[dict]:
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
                    "updated_at": "2026-06-30T10:00:00+08:00",
                    "ttl_seconds": 120,
                    "is_stale": False,
                    "source": "threshold_event_simulation",
                }
            },
            "equipment": {
                "sprinkler_system": {
                    "status": "available",
                    "confidence": 0.7,
                    "updated_at": "2026-06-30T10:00:00+08:00",
                    "ttl_seconds": 600,
                    "is_stale": False,
                    "source": "threshold_event_simulation",
                },
                "smoke_exhaust_system": {
                    "status": "available",
                    "confidence": 0.7,
                    "updated_at": "2026-06-30T10:00:00+08:00",
                    "ttl_seconds": 600,
                    "is_stale": False,
                    "source": "threshold_event_simulation",
                },
                "power_cutoff": {
                    "status": "recommended_check",
                    "confidence": 0.75,
                    "updated_at": "2026-06-30T10:00:00+08:00",
                    "ttl_seconds": 600,
                    "is_stale": False,
                    "source": "threshold_event_simulation",
                },
                "respiratory_protection": {
                    "status": "required_check",
                    "confidence": 0.8,
                    "updated_at": "2026-06-30T10:00:00+08:00",
                    "ttl_seconds": 600,
                    "is_stale": False,
                    "source": "threshold_event_simulation",
                },
            },
            "routes": {
                "east_evacuation_route": {
                    "route_id": "east_evacuation_route",
                    "route_type": "evacuation_route",
                    "direction": "east",
                    "status": "available",
                    "blocked_reason": None,
                    "confidence": 0.9,
                    "updated_at": "2026-06-30T10:00:00+08:00",
                    "ttl_seconds": 300,
                    "is_stale": False,
                    "source": "threshold_event_simulation",
                },
                "west_evacuation_route": {
                    "route_id": "west_evacuation_route",
                    "route_type": "evacuation_route",
                    "direction": "west",
                    "status": "available",
                    "blocked_reason": None,
                    "confidence": 0.7,
                    "updated_at": "2026-06-30T10:00:00+08:00",
                    "ttl_seconds": 300,
                    "is_stale": False,
                    "source": "threshold_event_simulation",
                },
            },
            "resources": {
                "fire_response_team": {
                    "status": "notify_required",
                    "confidence": 0.75,
                    "updated_at": "2026-06-30T10:00:00+08:00",
                    "ttl_seconds": 300,
                    "is_stale": False,
                    "source": "threshold_event_simulation",
                }
            },
            "occupancy": {},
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
                    "updated_at": "2026-06-30T10:02:00+08:00",
                    "ttl_seconds": 120,
                    "is_stale": False,
                    "source": "threshold_event_simulation",
                }
            },
            "equipment": {
                "sprinkler_system": {
                    "status": "failed",
                    "confidence": 0.45,
                    "updated_at": "2026-06-30T10:02:00+08:00",
                    "ttl_seconds": 600,
                    "is_stale": False,
                    "source": "threshold_event_simulation",
                },
                "smoke_exhaust_system": {
                    "status": "unknown",
                    "confidence": 0.3,
                    "updated_at": "2026-06-30T09:40:00+08:00",
                    "ttl_seconds": 600,
                    "is_stale": True,
                    "source": "threshold_event_simulation",
                },
                "power_cutoff": {
                    "status": "recommended_check",
                    "confidence": 0.75,
                    "updated_at": "2026-06-30T10:02:00+08:00",
                    "ttl_seconds": 600,
                    "is_stale": False,
                    "source": "threshold_event_simulation",
                },
                "respiratory_protection": {
                    "status": "required_check",
                    "confidence": 0.8,
                    "updated_at": "2026-06-30T10:02:00+08:00",
                    "ttl_seconds": 600,
                    "is_stale": False,
                    "source": "threshold_event_simulation",
                },
            },
            "routes": {
                "east_evacuation_route": {
                    "route_id": "east_evacuation_route",
                    "route_type": "evacuation_route",
                    "direction": "east",
                    "status": "blocked",
                    "blocked_reason": "debris_or_storage_blockage",
                    "raw_mention": "东侧疏散通道被杂物堵塞",
                    "confidence": 0.9,
                    "updated_at": "2026-06-30T10:02:00+08:00",
                    "ttl_seconds": 300,
                    "is_stale": False,
                    "source": "threshold_event_simulation",
                },
                "west_evacuation_route": {
                    "route_id": "west_evacuation_route",
                    "route_type": "evacuation_route",
                    "direction": "west",
                    "status": "available",
                    "blocked_reason": None,
                    "confidence": 0.65,
                    "updated_at": "2026-06-30T09:40:00+08:00",
                    "ttl_seconds": 300,
                    "is_stale": True,
                    "source": "threshold_event_simulation",
                },
            },
            "resources": {
                "fire_response_team": {
                    "status": "notify_required",
                    "confidence": 0.75,
                    "updated_at": "2026-06-30T10:02:00+08:00",
                    "ttl_seconds": 300,
                    "is_stale": False,
                    "source": "threshold_event_simulation",
                },
                "medical_team": {
                    "status": "standby_required",
                    "confidence": 0.75,
                    "updated_at": "2026-06-30T10:02:00+08:00",
                    "ttl_seconds": 300,
                    "is_stale": False,
                    "source": "threshold_event_simulation",
                },
                "evacuation_team": {
                    "status": "dispatch_required",
                    "confidence": 0.8,
                    "updated_at": "2026-06-30T10:02:00+08:00",
                    "ttl_seconds": 300,
                    "is_stale": False,
                    "source": "threshold_event_simulation",
                },
            },
            "occupancy": {
                "occupant_zone_3F_east": {
                    "zone_id": "occupant_zone_3F_east",
                    "status": "possible",
                    "trapped_people_estimate": None,
                    "injured_people_reported": False,
                    "confidence": 0.75,
                    "updated_at": "2026-06-30T10:02:00+08:00",
                    "ttl_seconds": 300,
                    "is_stale": False,
                    "source": "threshold_event_simulation",
                }
            },
        },
    ]


def main() -> None:
    _configure_utf8_stdout()

    result = run_event_triggered_agent_demo(
        build_demo_snapshots(),
        raw_input=(
            "Threshold-triggered simulation: electrical room temperature spike, "
            "high smoke, sprinkler failure, blocked east evacuation route, "
            "and possible trapped occupants."
        ),
    )

    compact_output = {
        "stage": result["stage"],
        "event_summary": result["event_simulation"]["event_summary"],
        "timeline": [
            {
                "step_index": item["step_index"],
                "timestamp": item["timestamp"],
                "event_count": item["event_count"],
                "event_types": [
                    event["event_type"] for event in item["events"]
                ],
            }
            for item in result["event_simulation"]["timeline"]
        ],
        "latest_event_candidates": result["event_simulation"][
            "latest_event_candidates"
        ],
        "agent_brain": {
            "risk_assessment": result["agent_brain"].get("risk_assessment"),
            "uncertainty_flags": result["agent_brain"].get("uncertainty_flags"),
            "decision_gate": result["agent_brain"].get("decision_gate"),
            "candidate_action_count": len(
                result["agent_brain"].get("candidate_actions", [])
            ),
            "blocked_action_count": len(
                result["agent_brain"].get("blocked_actions", [])
            ),
            "missing_confirmations": result["agent_brain"].get(
                "missing_confirmations",
                [],
            ),
        },
        "safety_checker": {
            "status": result["safety_checker"].get("status"),
            "summary": result["safety_checker"].get("summary"),
            "decision_gate": result["safety_checker"].get("decision_gate"),
            "requires_human_confirmation": result["safety_checker"].get(
                "requires_human_confirmation"
            ),
            "next_stage": result["safety_checker"].get("next_stage"),
        },
    }

    print(json.dumps(compact_output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
