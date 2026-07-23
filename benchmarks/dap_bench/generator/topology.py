"""Domain-specific topology vocabulary, independent of the proposed method."""

from __future__ import annotations

from typing import Any

DOMAIN_ACTIONS: dict[str, tuple[str, ...]] = {
    "Fire Emergency Response": (
        "ASSESS_ZONE",
        "EVACUATE_OCCUPANTS",
        "ISOLATE_FIRE_ZONE",
        "DEPLOY_SUPPRESSION",
        "VERIFY_ROUTE",
        "REQUEST_INCIDENT_COMMAND",
    ),
    "Industrial Incident Response": (
        "ASSESS_PROCESS_UNIT",
        "ISOLATE_CHEMICAL_SOURCE",
        "SHUTDOWN_EQUIPMENT",
        "ESTABLISH_EXCLUSION_ZONE",
        "DEPLOY_PROTECTIVE_EQUIPMENT",
        "REQUEST_PLANT_AUTHORIZATION",
    ),
    "Data Center Fault Response": (
        "ASSESS_SERVICE_CLUSTER",
        "ISOLATE_FAILED_RACK",
        "MIGRATE_SERVICE",
        "ENABLE_BACKUP_POWER",
        "RESTORE_COOLING",
        "REQUEST_OPERATOR_APPROVAL",
    ),
}

DOMAIN_STATE_KEYS: dict[str, tuple[str, ...]] = {
    "Fire Emergency Response": (
        "route_available",
        "smoke_spread",
        "temperature_safe",
        "equipment_available",
        "water_available",
        "occupancy_known",
        "entry_permitted",
        "structure_stable",
    ),
    "Industrial Incident Response": (
        "leak_contained",
        "pressure_safe",
        "shutdown_available",
        "restricted_zone_clear",
        "ppe_available",
        "perimeter_established",
        "sensor_agreement",
        "resource_available",
    ),
    "Data Center Fault Response": (
        "power_available",
        "cooling_available",
        "temperature_safe",
        "network_connected",
        "backup_generator_available",
        "migration_capacity_available",
        "operator_approved",
        "resource_below_saturation",
    ),
}

DOMAIN_SOURCE_DOCUMENTS: dict[str, tuple[str, ...]] = {
    "Fire Emergency Response": ("synthetic-fire-rule-catalog-v1",),
    "Industrial Incident Response": ("synthetic-industrial-rule-catalog-v1",),
    "Data Center Fault Response": ("synthetic-data-center-policy-catalog-v1",),
}


def topology_fingerprint_payload(
    *, actions: list[dict[str, Any]], dependencies: list[dict[str, Any]], topology_variant: int
) -> dict[str, Any]:
    """Return an ID-free canonical topology projection."""
    action_index = {item["action_id"]: index for index, item in enumerate(actions)}
    return {
        "variant": topology_variant,
        "actions": [
            {
                "position": item["position"],
                "predecessors": sorted(action_index[p] for p in item.get("predecessors", ())),
                "branch": item.get("branch", 0),
            }
            for item in actions
        ],
        "dependencies": [
            {
                "operator": item["operator"],
                "critical": item["critical"],
                "hard_blocker": item["hard_blocker"],
                "action_positions": sorted(action_index[a] for a in item["action_ids"]),
                "source_count": len(item.get("sources", ())),
            }
            for item in dependencies
        ],
    }
