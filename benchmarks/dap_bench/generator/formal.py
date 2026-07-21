"""Independent formal generator for reproducible DAP-Bench instances."""

from __future__ import annotations

from dataclasses import replace
import random
from typing import Any, Mapping

from ..contracts import DAPBenchInstance, Event, build_provenance, stable_hash
from .contracts import GENERATOR_VERSION, GeneratorConfig
from .oracle import compute_gold
from .manifests import generator_manifest
from .topology import (
    DOMAIN_ACTIONS,
    DOMAIN_SOURCE_DOCUMENTS,
    DOMAIN_STATE_KEYS,
    topology_fingerprint_payload,
)

EVENT_TYPES = (
    "STATE_CHANGED",
    "STATE_EXPIRED",
    "SENSOR_CONFLICT",
    "EVIDENCE_CONTRADICTED",
    "RULE_SUPERSEDED",
    "CONFIRMATION_EXPIRED",
    "RESOURCE_VERSION_CHANGED",
    "HARD_BLOCK_ACTIVATED",
)


class FormalGenerator:
    """Generate semantic instances without importing a proposed method."""

    version = GENERATOR_VERSION

    def __init__(self, config: GeneratorConfig | None = None) -> None:
        self.config = config or GeneratorConfig()

    def generate(
        self,
        *,
        seed: int,
        domain: str,
        scenario_index: int = 0,
        trajectory_index: int = 0,
        source_layer: str = "FORMAL_GENERATOR",
        split: str = "train",
        event_count: int | None = None,
    ) -> DAPBenchInstance:
        if domain not in DOMAIN_ACTIONS:
            raise ValueError(f"unknown domain: {domain}")
        if source_layer not in {"FORMAL_GENERATOR", "SIMULATION", "EXPERT_CURATED"}:
            raise ValueError(f"unknown source layer: {source_layer}")
        rng = random.Random(seed)
        config = self.config
        actions = self._actions(domain, scenario_index, rng)
        dependencies = self._dependencies(domain, scenario_index, actions, rng)
        state = self._state(domain, scenario_index, trajectory_index, rng)
        certificates = self._certificates(actions, dependencies)
        event_total = max(1, int(event_count if event_count is not None else config.event_count))
        events: list[Event] = []
        state_after = dict(state)
        for event_index in range(event_total):
            event = self._event(
                domain,
                scenario_index,
                event_index,
                dependencies,
                rng,
                adversarial=(scenario_index % 5 == 0),
            )
            events.append(event)
            state_after.update(self._apply_event(event, state_after, rng))
        current_event = events[-1]
        state_delta = {
            key: value
            for key, value in state_after.items()
            if state.get(key) != value
        }
        gold = compute_gold(
            dependencies=dependencies,
            actions=actions,
            certificates=certificates,
            event=current_event,
            resulting_snapshot=state_after,
        )
        topology_variant = scenario_index % 13 + (100 if split == "unseen_topology_test" else 0)
        topology_payload = topology_fingerprint_payload(
            actions=actions,
            dependencies=dependencies,
            topology_variant=topology_variant,
        )
        topology_fingerprint = stable_hash(topology_payload)
        event_combination_fingerprint = stable_hash(
            {
                "types": [event.event_type for event in events],
                "order": [event.sequence_index for event in events],
                "combination_signature": (
                    f"unseen-event-combination-{scenario_index:04d}"
                    if split == "unseen_event_combination_test"
                    else [event.event_type for event in events]
                ),
            }
        )
        adversarial = scenario_index % 5 == 0 or current_event.event_type in {
            "SENSOR_CONFLICT",
            "CONFIRMATION_EXPIRED",
            "HARD_BLOCK_ACTIVATED",
        }
        difficulty = "boundary" if adversarial else ("easy" if len(gold["affected_actions"]) <= 1 else "hard" if len(gold["affected_actions"]) >= 3 else "medium")
        instance_id = f"DAP-{source_layer[:3]}-{domain[:2].upper()}-{scenario_index:04d}-{trajectory_index:02d}"
        payload_for_provenance = {
            "instance_id": instance_id,
            "seed": seed,
            "generator_config": config.to_dict(),
            "topology_fingerprint": topology_fingerprint,
            "event_combination_fingerprint": event_combination_fingerprint,
        }
        provenance = build_provenance(
            source_layer=source_layer,
            version=self.version,
            source_documents=DOMAIN_SOURCE_DOCUMENTS[domain],
            rule_version=(
                f"{domain[:3].upper()}-RULE-UNSEEN-{1 + (scenario_index % 4)}"
                if split == "unseen_rule_version_test"
                else f"{domain[:3].upper()}-RULE-{1 + (scenario_index % 4)}"
            ),
            evidence_version=f"{domain[:3].upper()}-EVIDENCE-{1 + (scenario_index % 3)}",
            state_simulator_version="dap-state-simulator-1.0.0",
            payload=payload_for_provenance,
            timestamp=f"2025-01-01T00:{(scenario_index + trajectory_index) % 60:02d}:00+00:00",
        )
        gold_layers = {
            "dependencies": "ORACLE_GOLD",
            "direct_invalidations": "ORACLE_GOLD",
            "affected_dependencies": "ORACLE_GOLD",
            "affected_obligations": "ORACLE_GOLD",
            "affected_actions": "ORACLE_GOLD",
            "affected_steps": "ORACLE_GOLD",
            "revoked_certificates": "ORACLE_GOLD",
            "mode": "ORACLE_GOLD",
            "repair": "ORACLE_GOLD",
            "release": "ORACLE_GOLD",
            "reverification": "ORACLE_GOLD",
            "full_verification": "DERIVED_GOLD",
        }
        instance = DAPBenchInstance(
            instance_id=instance_id,
            domain=domain,
            source_layer=source_layer,
            scenario_id=f"SCN-{domain[:2].upper()}-{scenario_index:04d}",
            trajectory_id=f"TRJ-{domain[:2].upper()}-{scenario_index:04d}-{trajectory_index:02d}",
            trajectory_step=len(events) - 1,
            initial_snapshot=state,
            initial_plan_version=f"PLAN-{scenario_index:04d}-V1",
            initial_dependencies=tuple(dependencies),
            initial_actah={
                "plan_actions": actions,
                "nodes": [
                    {"node_id": f"NODE-{item['action_id']}", "type": "ACTION", "label": item["action_id"]}
                    for item in actions
                ]
                + [
                    {"node_id": f"NODE-{item['dependency_id']}", "type": "DEPENDENCY", "label": item["operator"]}
                    for item in dependencies
                ],
                "edges": [
                    {"source": item["dependency_id"], "target": action_id, "relation": "supports"}
                    for item in dependencies
                    for action_id in item["action_ids"]
                ],
                "semantic_version": "ACTAH-independent-generator-1",
            },
            initial_certificates=tuple(certificates),
            event_sequence=tuple(events),
            current_event=current_event,
            resulting_snapshot=state_after,
            state_delta=state_delta,
            gold_direct_invalidations=gold["direct_invalidations"],
            gold_affected_dependencies=gold["affected_dependencies"],
            gold_affected_obligations=gold["affected_obligations"],
            gold_affected_actions=gold["affected_actions"],
            gold_affected_steps=gold["affected_steps"],
            gold_revoked_certificates=gold["revoked_certificates"],
            gold_mode=gold["mode"],
            gold_repair_status=gold["repair_status"],
            gold_allowed_repairs=gold["allowed_repairs"],
            gold_forbidden_repairs=gold["forbidden_repairs"],
            gold_optimal_cost=gold["optimal_cost"],
            gold_release_verdict=gold["release_verdict"],
            gold_reverification_scope=gold["reverification_scope"],
            gold_full_verification_result=gold["full_verification_result"],
            gold_layers=gold_layers,
            provenance=provenance,
            generation_manifest={
                **generator_manifest(
                    seed=seed,
                    domain=domain,
                    scenario_index=scenario_index,
                    trajectory_index=trajectory_index,
                    split=split,
                    source_layer=source_layer,
                    config=config,
                ),
                "event_count": event_total,
            },
            generator_or_annotation_version=self.version,
            split=split,
            adversarial=adversarial,
            difficulty=difficulty,
            topology_fingerprint=topology_fingerprint,
            event_combination_fingerprint=event_combination_fingerprint,
        )
        # Fill the provenance checksum after the immutable semantic payload is known.
        return replace(instance, provenance=replace(provenance, checksum=instance.content_checksum()))

    def _actions(self, domain: str, scenario_index: int, rng: random.Random) -> list[dict[str, Any]]:
        names = list(DOMAIN_ACTIONS[domain])
        count = min(self.config.action_count, len(names))
        offset = scenario_index % len(names)
        selected = [names[(offset + index) % len(names)] for index in range(count)]
        selected_ids = [f"ACT-{name}" for name in selected]
        actions: list[dict[str, Any]] = []
        for index, action in enumerate(selected):
            predecessors = () if index == 0 else ((selected_ids[index - 1],) if index % 2 else (selected_ids[index - 1], selected_ids[max(0, index - 2)]))
            actions.append(
                {
                    "action_id": f"ACT-{action}",
                    "step_id": f"STEP-{scenario_index:04d}-{index:02d}",
                    "position": index,
                    "branch": (index + scenario_index) % max(1, self.config.plan_branching_factor),
                    "predecessors": predecessors,
                    "parameters": {"zone": f"Z{(scenario_index + index) % 6}"},
                }
            )
        return actions

    def _dependencies(
        self,
        domain: str,
        scenario_index: int,
        actions: list[dict[str, Any]],
        rng: random.Random,
    ) -> list[dict[str, Any]]:
        state_keys = DOMAIN_STATE_KEYS[domain]
        operators = ("AND", "OR", "NOT", "THRESHOLD")
        dependencies: list[dict[str, Any]] = []
        for index in range(self.config.dependency_count):
            action = actions[index % len(actions)]
            source_ids = () if index < 2 else (f"DEP-{index - 1:03d}",) if index % 3 else (f"DEP-{index - 1:03d}", f"DEP-{index - 2:03d}")
            dependencies.append(
                {
                    "dependency_id": f"DEP-{index:03d}",
                    "kind": ("STATE", "RULE", "EVIDENCE", "AUTHORITY")[index % 4],
                    "target": state_keys[index % len(state_keys)],
                    "action_ids": (action["action_id"],),
                    "sources": source_ids,
                    "operator": operators[(index + scenario_index) % len(operators)],
                    "threshold": 2 if operators[(index + scenario_index) % len(operators)] == "THRESHOLD" else None,
                    "critical": (index / max(1, self.config.dependency_count)) < self.config.critical_dependency_ratio,
                    "hard_blocker": (index % max(2, int(1 / max(0.01, self.config.hard_blocker_ratio)))) == 0,
                    "authority": "safety-engine" if index % 4 == 0 else "sensor",
                    "version": f"v{1 + scenario_index % 4}",
                    "valid_from": 0,
                    "valid_until": 100 if rng.random() > self.config.state_expiry_probability else 2,
                }
            )
        return dependencies

    def _state(self, domain: str, scenario_index: int, trajectory_index: int, rng: random.Random) -> dict[str, Any]:
        state = {key: True for key in DOMAIN_STATE_KEYS[domain]}
        state.update(
            {
                "timestamp": 0,
                "rule_version": f"{domain[:3].upper()}-RULE-{1 + scenario_index % 4}",
                "resource_version": "resource-v1",
                "repair_feasible": rng.random() < self.config.repair_feasibility,
                "snapshot_id": f"SNAP-{scenario_index:04d}-0",
                "trajectory_variant": trajectory_index,
            }
        )
        return state

    def _certificates(self, actions: list[dict[str, Any]], dependencies: list[dict[str, Any]]) -> list[dict[str, Any]]:
        result = []
        for index, action in enumerate(actions):
            result.append(
                {
                    "certificate_id": f"CERT-{index:03d}",
                    "action_id": action["action_id"],
                    "dependency_ids": tuple(item["dependency_id"] for item in dependencies if action["action_id"] in item["action_ids"]),
                    "status": "VALID",
                    "plan_version": "V1",
                }
            )
        return result

    def _event(
        self,
        domain: str,
        scenario_index: int,
        event_index: int,
        dependencies: list[dict[str, Any]],
        rng: random.Random,
        *,
        adversarial: bool,
    ) -> Event:
        if adversarial:
            event_type = EVENT_TYPES[(scenario_index + event_index) % len(EVENT_TYPES)]
        else:
            event_type = EVENT_TYPES[(scenario_index * 3 + event_index) % len(EVENT_TYPES)]
        count = 1 if rng.random() < self.config.event_locality else max(1, min(3, len(dependencies) // 2))
        selected = sorted(rng.sample([item["dependency_id"] for item in dependencies], count))
        if event_type == "HARD_BLOCK_ACTIVATED":
            hard = [item["dependency_id"] for item in dependencies if item["hard_blocker"]]
            selected = sorted(set(selected) | set(hard[:1]))
        severity = min(1.0, max(0.05, self.config.event_severity + (0.2 if event_type in {"HARD_BLOCK_ACTIVATED", "RULE_SUPERSEDED"} else 0.0)))
        return Event(
            event_id=f"EV-{scenario_index:04d}-{event_index:02d}",
            event_type=event_type,
            timestamp=event_index + 1,
            severity=severity,
            affected_dependencies=tuple(selected),
            attributes={
                "domain": domain,
                "rule_version": f"{domain[:3].upper()}-RULE-{1 + (scenario_index + event_index) % 4}",
                "authoritative": event_type in {"HARD_BLOCK_ACTIVATED", "RULE_SUPERSEDED"},
            },
            sequence_index=event_index,
            delayed=event_type in {"STATE_EXPIRED", "CONFIRMATION_EXPIRED"},
        )

    def _apply_event(self, event: Event, state: Mapping[str, Any], rng: random.Random) -> dict[str, Any]:
        update: dict[str, Any] = {"timestamp": event.timestamp, "snapshot_id": f"{state.get('snapshot_id', 'SNAP')}-{event.sequence_index + 1}"}
        if event.event_type in {"STATE_EXPIRED", "SENSOR_CONFLICT", "EVIDENCE_CONTRADICTED", "HARD_BLOCK_ACTIVATED"}:
            update["repair_feasible"] = False if event.event_type == "HARD_BLOCK_ACTIVATED" else state.get("repair_feasible", True)
        if event.event_type == "RULE_SUPERSEDED":
            update["rule_version"] = str(event.attributes.get("rule_version"))
        if event.event_type == "RESOURCE_VERSION_CHANGED":
            update["resource_version"] = f"resource-v{event.sequence_index + 2}"
        return update


def regenerate_instance(manifest: Mapping[str, Any]) -> DAPBenchInstance:
    config = GeneratorConfig(**dict(manifest["config"]))
    return FormalGenerator(config).generate(
        seed=int(manifest["seed"]),
        domain=str(manifest["domain"]),
        scenario_index=int(manifest.get("scenario_index", 0)),
        trajectory_index=int(manifest.get("trajectory_index", 0)),
        source_layer=str(manifest.get("source_layer", "FORMAL_GENERATOR")),
        split=str(manifest.get("split", "train")),
        event_count=int(manifest.get("event_count", config.event_count)),
    )


__all__ = ["FormalGenerator", "regenerate_instance"]
