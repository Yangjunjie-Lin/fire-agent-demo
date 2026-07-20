"""Canonical External Judge probe exit-code mapping."""

from __future__ import annotations

from scripts.evaluation.external.deepeval.capabilities.probe_judge_endpoint import (
    _exit_code_for_result,
)
from scripts.evaluation.external.deepeval.probe_judge_endpoint import main as probe_main


def test_external_probe_resolved_exit_code() -> None:
    assert _exit_code_for_result({"exit_status": "resolved", "selected_adapter": "openai_compatible"}) == 0


def test_external_probe_model_unresolved_exit_code() -> None:
    assert _exit_code_for_result({"exit_status": "judge_model_unresolved"}) == 2


def test_external_probe_both_protocols_unresolved_exit_code() -> None:
    assert _exit_code_for_result({"exit_status": "both_protocols_unresolved"}) == 3


def test_external_probe_authentication_failure_exit_code() -> None:
    assert _exit_code_for_result({"exit_status": "authentication_failure"}) == 4


def test_external_probe_malformed_config_exit_code() -> None:
    assert _exit_code_for_result({"exit_status": "malformed_config"}) == 5


def test_external_probe_budget_exhausted_exit_code() -> None:
    assert _exit_code_for_result({"exit_status": "budget_exhausted"}) == 6


def test_probe_cli_returns_two_when_model_unresolved(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("DEEPEVAL_JUDGE_MODEL", raising=False)
    monkeypatch.delenv("DEEPEVAL_JUDGE_API_KEY", raising=False)
    monkeypatch.setattr(
        "scripts.evaluation.external.deepeval.probe_judge_endpoint.refuse_forbidden_imports",
        lambda: None,
    )
    monkeypatch.setattr(
        "scripts.evaluation.external.deepeval.probe_judge_endpoint.refuse_agent_credentials",
        lambda *args, **kwargs: None,
    )
    code = probe_main(["--output", str(tmp_path / "judge.json"), "--dry-run"])
    assert code == 2
