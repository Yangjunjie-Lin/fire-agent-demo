"""YAML judge model placeholders must never be sent literally to the endpoint."""

from __future__ import annotations

import yaml

from scripts.evaluation.external.deepeval._isolation import resolve_judge_model

REPO_ROOT_CONFIG = (
    __import__("pathlib").Path(__file__).resolve().parents[3]
    / "configs"
    / "evaluation"
    / "external_deepeval_v1.yaml"
)


def test_config_uses_placeholder_token() -> None:
    config = yaml.safe_load(REPO_ROOT_CONFIG.read_text(encoding="utf-8"))
    assert config["judge"]["model"] == "live-judge-model-placeholder"


def test_placeholder_is_not_returned_as_literal_model() -> None:
    resolved = resolve_judge_model(
        "live-judge-model-placeholder",
        environment={"DEEPEVAL_JUDGE_MODEL": "resolved-judge-from-env"},
    )
    assert resolved == "resolved-judge-from-env"
    assert resolved != "live-judge-model-placeholder"


def test_placeholder_without_env_is_unresolved() -> None:
    try:
        resolve_judge_model("live-judge-model-placeholder", environment={})
    except SystemExit as exc:
        assert int(exc.code or 0) == 2
    else:
        raise AssertionError("placeholder without env must not resolve literally")
