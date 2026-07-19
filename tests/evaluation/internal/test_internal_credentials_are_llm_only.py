"""Internal live evaluation may use LLM_* credentials only."""

from __future__ import annotations

import pytest

from scripts.evaluation.internal._isolation import refuse_deepeval_credentials


def test_refuse_deepeval_credentials_offline_is_noop() -> None:
    refuse_deepeval_credentials(
        {"DEEPEVAL_JUDGE_API_KEY": "judge-secret"},
        live=False,
    )


def test_refuse_deepeval_credentials_live_blocks_judge_key() -> None:
    with pytest.raises(RuntimeError, match="cross_credential"):
        refuse_deepeval_credentials(
            {"DEEPEVAL_JUDGE_API_KEY": "judge-secret", "LLM_API_KEY": "agent-secret"},
            live=True,
        )


def test_llm_only_environment_is_accepted_for_live() -> None:
    refuse_deepeval_credentials(
        {"LLM_API_KEY": "agent-secret", "LLM_MODEL": "fixture-model"},
        live=True,
    )
