"""Unresolved Judge model/protocol must exit with dedicated non-zero codes."""

from __future__ import annotations

from scripts.evaluation.external.deepeval._isolation import resolve_judge_model
from scripts.evaluation.external.deepeval.probe_judge_endpoint import main as probe_main
from scripts.evaluation.external.deepeval.capabilities.probe_judge_endpoint import (
    _exit_code_for_result,
)


def test_resolve_judge_model_unresolved_exits_two() -> None:
    try:
        resolve_judge_model(
            "live-judge-model-placeholder",
            environment={},
            allow_mock_placeholder=False,
        )
    except SystemExit as exc:
        assert int(exc.code or 0) == 2
    else:
        raise AssertionError("expected SystemExit(2) for unresolved judge model")


def test_probe_cli_returns_two_when_model_unresolved(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("DEEPEVAL_JUDGE_MODEL", raising=False)
    monkeypatch.delenv("DEEPEVAL_JUDGE_API_KEY", raising=False)
    # Other tests may have already imported runtime stages in-process.
    monkeypatch.setattr(
        "scripts.evaluation.external.deepeval.probe_judge_endpoint.refuse_forbidden_imports",
        lambda: None,
    )
    monkeypatch.setattr(
        "scripts.evaluation.external.deepeval.probe_judge_endpoint.refuse_agent_credentials",
        lambda *args, **kwargs: None,
    )
    code = probe_main(
        [
            "--output",
            str(tmp_path / "judge.json"),
            "--dry-run",
        ]
    )
    assert code == 2


def test_both_protocols_unresolved_exit_code_is_three() -> None:
    assert (
        _exit_code_for_result(
            {"exit_status": "both_protocols_unresolved", "selected_adapter": None}
        )
        == 3
    )


def test_authentication_failure_exit_code_is_four() -> None:
    assert (
        _exit_code_for_result(
            {"exit_status": "authentication_failure", "selected_adapter": None}
        )
        == 4
    )
