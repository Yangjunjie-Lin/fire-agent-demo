"""Effective contract and disabled resource normalization tests."""

from __future__ import annotations

import pytest

from fire_agent_demo.control_planes.evaluation.resource_experiments.config import (
    ExperimentConfigError,
    RequiredLayers,
    parse_required_layers,
    resolve_required_layers,
)
from fire_agent_demo.control_planes.evaluation.resource_experiments.effective_contract import (
    validate_effective_experiment_contract,
)
from fire_agent_demo.shared.resources.disabled_resources import normalize_disabled_resources


class _Cfg:
    class rule_layer:
        enabled = True

    class knowledge_layer:
        enabled = True
        require_triples = True

    class dynamic_layer:
        enabled = True


def test_explicit_no_rule_layer_ablation_allowed():
    class _Exp:
        required_layers = parse_required_layers(
            {
                "rule_layer": False,
                "evidence_layer": True,
                "kg_triples": True,
                "dynamic_state": False,
            }
        )

    result = validate_effective_experiment_contract(
        experiment=_Exp(),
        resource_config=_Cfg(),
        effective_manifest={
            "resource_formal_eligible": True,
            "effective_rule_count": 0,
            "effective_evidence_chunk_count": 2,
            "effective_triple_count": 1,
            "dynamic_snapshot_suppressed": True,
            "real_world_execution_allowed": False,
        },
        formal_gate_passed=True,
        formal_mode=True,
    )
    assert result.passed is True
    assert "rule_layer" not in result.required_layers


def test_resolve_required_layers_from_resource_config():
    class _Exp:
        required_layers = RequiredLayers()

    layers = resolve_required_layers(experiment=_Exp(), resource_config=_Cfg())
    assert layers.rule_layer is True
    assert layers.kg_triples is True
    assert layers.dynamic_state is True


def test_disabled_token_sorting_and_deduplication():
    assert normalize_disabled_resources(["dynamic", "4c", "dynamic"]) == [
        "dynamic_state"
    ]


def test_unknown_token_raises_config_error():
    from fire_agent_demo.shared.resources.disabled_resources import DisabledResourceTokenError

    with pytest.raises(DisabledResourceTokenError):
        normalize_disabled_resources(["not_a_layer"])
