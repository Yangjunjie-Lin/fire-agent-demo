"""Tests for FireAgent runtime configuration infrastructure."""

from __future__ import annotations

import copy

import pytest

from fire_agent_demo.runtime.stages.risk.models import (
    CONFIDENCE_LEVEL_THRESHOLDS,
    CONFIDENCE_WEIGHTS,
    RISK_LEVEL_THRESHOLDS,
    RISK_WEIGHTS,
)
from fire_agent_demo.shared.config import (
    RuntimeConfigValidationError,
    config_fingerprint,
    load_runtime_config,
    validate_runtime_config_dict,
)
from fire_agent_demo.shared.config.loader import DEFAULT_RUNTIME_CONFIG_PATH
from fire_agent_demo.runtime.stages.context.evidence.knowledge.evidence_retriever import (
    GRAPH_EXPANSION_SCORE,
    MAX_GRAPH_EXPANSION_PER_ENTITY,
    MAX_GRAPH_PATHS_PER_CHUNK,
    MAX_GRAPH_SCORE_PER_CHUNK,
    MAX_TRIPLES_PER_CHUNK,
    MIN_EVIDENCE_SCORE,
    VECTOR_SCORE_SCALE,
)


def test_schema_validates_default_runtime_config() -> None:
    config = load_runtime_config()
    assert config.config_id == "fireagent_runtime_default_v1"
    assert config.schema_version == "fireagent-runtime-config-v1"
    assert DEFAULT_RUNTIME_CONFIG_PATH.is_file()
    validate_runtime_config_dict(config.to_resolved_dict())


def test_config_fingerprint_is_stable() -> None:
    first = load_runtime_config()
    second = load_runtime_config()
    assert config_fingerprint(first) == config_fingerprint(second)
    assert len(config_fingerprint(first)) == 64


def test_invalid_risk_weights_fail() -> None:
    payload = load_runtime_config().to_resolved_dict()
    payload = copy.deepcopy(payload)
    payload["risk"]["life_safety_weight"] = 0.99
    with pytest.raises(RuntimeConfigValidationError, match="risk weights"):
        validate_runtime_config_dict(payload)


def test_invalid_confidence_weights_fail() -> None:
    payload = load_runtime_config().to_resolved_dict()
    payload = copy.deepcopy(payload)
    payload["risk"]["evidence_support_weight"] = 0.99
    with pytest.raises(RuntimeConfigValidationError, match="confidence weights"):
        validate_runtime_config_dict(payload)


def test_defaults_match_module_constants() -> None:
    config = load_runtime_config()
    retrieval = config.retrieval
    risk = config.risk
    safety = config.safety
    execution = config.execution
    safe_router = config.safe_router

    assert retrieval.rule_top_k == 5
    assert retrieval.evidence_top_k == 5
    assert retrieval.minimum_evidence_score == MIN_EVIDENCE_SCORE
    assert retrieval.vector_score_scale == VECTOR_SCORE_SCALE
    assert retrieval.graph_expansion_score == GRAPH_EXPANSION_SCORE
    assert retrieval.max_graph_score_per_chunk == MAX_GRAPH_SCORE_PER_CHUNK
    assert retrieval.max_graph_expansion_per_entity == MAX_GRAPH_EXPANSION_PER_ENTITY
    assert retrieval.max_graph_paths_per_chunk == MAX_GRAPH_PATHS_PER_CHUNK
    assert retrieval.max_triples_per_chunk == MAX_TRIPLES_PER_CHUNK

    assert risk.risk_weights() == RISK_WEIGHTS
    assert risk.confidence_weights() == CONFIDENCE_WEIGHTS
    assert risk.risk_level_thresholds() == RISK_LEVEL_THRESHOLDS
    assert risk.confidence_level_thresholds() == CONFIDENCE_LEVEL_THRESHOLDS

    assert risk.low_threshold == 0.30
    assert risk.medium_threshold == 0.55
    assert risk.high_threshold == 0.75
    assert risk.dynamic_state_confidence_weight == 0.25
    assert risk.human_confirmation_weight == 0.20

    assert safe_router.parse_confidence_degraded_threshold == 0.78
    assert safe_router.evidence_required_threshold == 0.5
    assert safe_router.dynamic_state_threshold == 0.5

    assert safety.evidence_insufficiency_threshold == 0.35
    assert safety.hitl_escalation_threshold == 0.55
    assert safety.final_release_threshold == 0.50

    assert execution.deterministic_seed == 20260710
    assert execution.real_world_execution_allowed is False
    assert execution.allow_persist is False
