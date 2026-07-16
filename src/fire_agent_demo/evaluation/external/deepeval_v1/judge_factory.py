"""Create a Judge only after the user selects an execution provider."""

from __future__ import annotations

from typing import Any

from .providers.mock_judge import MockJudge


def create_judge(config: dict[str, Any], override: str | None = None) -> Any:
    judge_config = dict(config.get("judge") or {})
    provider = str(override or judge_config.get("provider") or "mock")
    if provider == "mock":
        return MockJudge(judge_config)
    if provider == "openai_compatible":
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
    raise ValueError(f"unsupported judge provider: {provider}")
