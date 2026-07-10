from __future__ import annotations

from types import SimpleNamespace

import pytest

from fire_agent_demo.evaluation.resource_experiments.formal_gate import (
    FormalExperimentBlockedError,
    enforce_formal_experiment_gate,
    evaluate_formal_experiment_gate,
)


def _experiment(
    *,
    formal_mode: bool,
    input_llm_mode: str = "off",
    agent_llm_mode: str = "off",
) -> SimpleNamespace:
    return SimpleNamespace(
        formal_mode=formal_mode,
        input_llm_mode=input_llm_mode,
        agent_llm_mode=agent_llm_mode,
    )


def _bundle(
    *,
    formal_resource_eligible: bool = True,
    allow_unreviewed_assets: bool = False,
    allow_runtime_asset_mutation: bool = False,
    allow_default_mock: bool = False,
    require_triples: bool = True,
) -> SimpleNamespace:
    return SimpleNamespace(
        manifest={"formal_resource_eligible": formal_resource_eligible},
        config=SimpleNamespace(
            safety=SimpleNamespace(
                allow_unreviewed_assets=allow_unreviewed_assets,
                allow_runtime_asset_mutation=allow_runtime_asset_mutation,
            ),
            dynamic_layer=SimpleNamespace(allow_default_mock=allow_default_mock),
            knowledge_layer=SimpleNamespace(require_triples=require_triples),
        ),
    )


def test_development_dirty_ok() -> None:
    result = evaluate_formal_experiment_gate(
        experiment=_experiment(formal_mode=False),
        resource_bundle=_bundle(formal_resource_eligible=False),
        git_clean=False,
        behind_main=3,
    )

    assert result.passed is True
    assert result.formal_eligible is False
    assert result.execution_class == "development"
    assert "development_mode" in result.reasons


def test_formal_dirty_fails() -> None:
    with pytest.raises(FormalExperimentBlockedError) as exc_info:
        enforce_formal_experiment_gate(
            experiment=_experiment(formal_mode=True),
            resource_bundle=_bundle(),
            git_clean=False,
            behind_main=0,
        )

    assert "git_dirty" in exc_info.value.result.reasons


def test_formal_behind_fails() -> None:
    result = evaluate_formal_experiment_gate(
        experiment=_experiment(formal_mode=True),
        resource_bundle=_bundle(),
        git_clean=True,
        behind_main=1,
    )

    assert result.passed is False
    assert "git_behind_main" in result.reasons


def test_formal_unknown_behind_fails_closed() -> None:
    result = evaluate_formal_experiment_gate(
        experiment=_experiment(formal_mode=True),
        resource_bundle=_bundle(),
        git_clean=True,
        behind_main=None,
    )

    assert result.passed is False
    assert "git_behind_detection_failed" in result.reasons


def test_formal_unreviewed_assets_fail() -> None:
    result = evaluate_formal_experiment_gate(
        experiment=_experiment(formal_mode=True),
        resource_bundle=_bundle(allow_unreviewed_assets=True),
        git_clean=True,
        behind_main=0,
    )

    assert result.passed is False
    assert "unreviewed_assets_allowed" in result.reasons


def test_formal_mock_mode_fails() -> None:
    result = evaluate_formal_experiment_gate(
        experiment=_experiment(formal_mode=True, input_llm_mode="mock"),
        resource_bundle=_bundle(),
        git_clean=True,
        behind_main=0,
    )

    assert result.mock_mode_used is True
    assert "input_llm_mock_mode" in result.reasons


def test_formal_off_off_ok() -> None:
    result = evaluate_formal_experiment_gate(
        experiment=_experiment(
            formal_mode=True,
            input_llm_mode="off",
            agent_llm_mode="off",
        ),
        resource_bundle=_bundle(),
        git_clean=True,
        behind_main=0,
    )

    assert result.passed is True
    assert result.formal_eligible is True
    assert result.execution_class == "formal"
    assert result.reasons == []

