"""Post-ablation effective experiment contract validation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class RequiredLayersConfig:
    rule_layer: bool | None = None
    evidence_layer: bool | None = None
    kg_triples: bool | None = None
    dynamic_state: bool | None = None


@dataclass(frozen=True)
class EffectiveExperimentContractResult:
    passed: bool
    resource_formal_eligible: bool
    experiment_formal_eligible: bool
    reasons: list[str] = field(default_factory=list)
    required_layers: list[str] = field(default_factory=list)
    available_layers: list[str] = field(default_factory=list)


def resolve_required_layers(
    *,
    experiment: Any,
    resource_config: Any,
) -> RequiredLayersConfig:
    raw = getattr(experiment, "raw", None) or {}
    if not isinstance(raw, dict):
        raw = {}
    configured = raw.get("required_layers") or {}
    knowledge = getattr(resource_config, "knowledge_layer", None)
    dynamic = getattr(resource_config, "dynamic_layer", None)
    rule = getattr(resource_config, "rule_layer", None)

    def _layer(name: str, default: bool | None) -> bool | None:
        if isinstance(configured, dict) and name in configured:
            return bool(configured[name])
        return default

    return RequiredLayersConfig(
        rule_layer=_layer("rule_layer", bool(getattr(rule, "enabled", True))),
        evidence_layer=_layer(
            "evidence_layer",
            bool(getattr(knowledge, "enabled", True)),
        ),
        kg_triples=_layer(
            "kg_triples",
            bool(getattr(knowledge, "require_triples", False)),
        ),
        dynamic_state=_layer(
            "dynamic_state",
            bool(getattr(dynamic, "enabled", False)),
        ),
    )


def validate_effective_experiment_contract(
    *,
    experiment: Any,
    resource_config: Any,
    effective_manifest: dict[str, Any],
    dynamic_state_policy: dict[str, Any] | None = None,
    formal_gate_passed: bool = False,
    formal_mode: bool = False,
    resource_mutation_detected: bool = False,
    formal_case_failures: int = 0,
    effective_manifest_validation_passed: bool | None = None,
) -> EffectiveExperimentContractResult:
    """Validate that the effective resource bundle satisfies experiment contract."""
    _ = dynamic_state_policy
    reasons: list[str] = []
    required: list[str] = []
    available: list[str] = []

    resource_formal_eligible = bool(
        effective_manifest.get("resource_formal_eligible")
        or effective_manifest.get("formal_resource_eligible")
    )
    if not resource_formal_eligible:
        reasons.append("effective_resource_not_formal_eligible")

    if bool(effective_manifest.get("real_world_execution_allowed")):
        reasons.append("real_world_execution_allowed")

    rule_count = int(effective_manifest.get("effective_rule_count") or 0)
    evidence_count = int(
        effective_manifest.get("effective_evidence_chunk_count") or 0
    )
    triple_count = int(effective_manifest.get("effective_triple_count") or 0)
    dynamic_suppressed = bool(effective_manifest.get("dynamic_snapshot_suppressed"))

    if rule_count > 0:
        available.append("rule_layer")
    if evidence_count > 0:
        available.append("evidence_layer")
    if triple_count > 0:
        available.append("kg_triples")
    if not dynamic_suppressed:
        available.append("dynamic_state")

    layers = resolve_required_layers(
        experiment=experiment,
        resource_config=resource_config,
    )
    if layers.rule_layer:
        required.append("rule_layer")
        if rule_count <= 0:
            reasons.append("missing_required_rule_layer")
    if layers.evidence_layer:
        required.append("evidence_layer")
        if evidence_count <= 0:
            reasons.append("missing_required_evidence_layer")
    if layers.kg_triples:
        required.append("kg_triples")
        if triple_count <= 0:
            reasons.append("missing_required_kg_triples")
    if layers.dynamic_state:
        required.append("dynamic_state")
        if dynamic_suppressed:
            reasons.append("missing_required_dynamic_state")

    if effective_manifest_validation_passed is False:
        reasons.append("effective_manifest_validation_failed")
    if resource_mutation_detected:
        reasons.append("resource_mutation_detected")
    if formal_case_failures > 0:
        reasons.append("formal_case_failures")
    if formal_mode and not formal_gate_passed:
        reasons.append("formal_gate_failed")

    passed = not reasons
    experiment_formal_eligible = passed and formal_mode and formal_gate_passed
    return EffectiveExperimentContractResult(
        passed=passed,
        resource_formal_eligible=resource_formal_eligible,
        experiment_formal_eligible=experiment_formal_eligible,
        reasons=reasons,
        required_layers=required,
        available_layers=available,
    )
