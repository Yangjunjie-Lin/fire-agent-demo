"""External live evaluation may use DEEPEVAL_JUDGE_* credentials only."""

from __future__ import annotations

import pytest

from scripts.evaluation.external.deepeval._isolation import refuse_agent_credentials


def test_refuse_agent_credentials_offline_is_noop() -> None:
    refuse_agent_credentials({"LLM_API_KEY": "agent-secret"}, live=False)


def test_refuse_agent_credentials_live_blocks_llm_key() -> None:
    with pytest.raises(RuntimeError, match="cross_credential"):
        refuse_agent_credentials(
            {
                "LLM_API_KEY": "agent-secret",
                "DEEPEVAL_JUDGE_API_KEY": "judge-secret",
            },
            live=True,
        )


def test_judge_only_environment_is_accepted_for_live() -> None:
    refuse_agent_credentials(
        {
            "DEEPEVAL_JUDGE_API_KEY": "judge-secret",
            "DEEPEVAL_JUDGE_MODEL": "fixture-judge",
        },
        live=True,
    )
