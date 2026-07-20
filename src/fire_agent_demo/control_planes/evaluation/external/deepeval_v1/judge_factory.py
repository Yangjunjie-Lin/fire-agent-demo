"""Create DeepEval adapters without coupling provider identity to transport."""

from __future__ import annotations

from typing import Any

from .providers.mock_judge import MockJudge


def create_deepeval_judge(config: dict[str, Any]) -> Any:
    judge_config = dict(config.get("judge") or {})
    adapter = str(judge_config.get("adapter") or "").strip()
    if adapter == "mock":
        return MockJudge(judge_config)
    if adapter == "openai_compatible":
        try:
            from .providers.openai_compatible_judge import OpenAICompatibleJudge
            from deepeval import __version__ as _unused_version

            del _unused_version
        except ImportError as exc:
            raise RuntimeError(
                "DeepEval is not installed. Install the optional dependency with "
                "'python -m pip install -r requirements-deepeval-external.txt'."
            ) from exc
        return OpenAICompatibleJudge(judge_config)
    if adapter == "anthropic_compatible":
        try:
            from .providers.anthropic_compatible_judge import AnthropicCompatibleJudge
            from deepeval import __version__ as _unused_version

            del _unused_version
        except ImportError as exc:
            raise RuntimeError(
                "DeepEval is not installed. Install the optional dependency with "
                "'python -m pip install -r requirements-deepeval-external.txt'."
            ) from exc
        return AnthropicCompatibleJudge(judge_config)
    raise ValueError(f"unsupported judge adapter: {adapter or '<missing>'}")


# Backward-compatible internal function name.
create_judge = create_deepeval_judge

__all__ = ["create_deepeval_judge", "create_judge"]
