from __future__ import annotations

import os
import sys
import types
from typing import Any


def install_optional_llm_dependency_stubs() -> None:
    """Install tiny import-time stubs for optional LLM SDK dependencies.

    The full-flow tests exercise deterministic fallback paths. They should not
    require network SDK packages when no LLM API key is configured.
    """
    if "openai" not in sys.modules:
        openai = types.ModuleType("openai")

        class OpenAIError(Exception):
            pass

        class APIConnectionError(OpenAIError):
            pass

        class APITimeoutError(OpenAIError):
            pass

        class APIStatusError(OpenAIError):
            def __init__(
                self,
                *args: Any,
                status_code: int = 500,
                response: Any | None = None,
                **kwargs: Any,
            ) -> None:
                super().__init__(*args)
                self.status_code = status_code
                self.response = response or types.SimpleNamespace(text="")

        class OpenAI:
            def __init__(self, *args: Any, **kwargs: Any) -> None:
                self.chat = types.SimpleNamespace(
                    completions=types.SimpleNamespace(create=self._not_called)
                )

            def _not_called(self, *args: Any, **kwargs: Any) -> Any:
                raise OpenAIError("offline test stub should not call OpenAI")

        openai.OpenAI = OpenAI
        openai.OpenAIError = OpenAIError
        openai.APIConnectionError = APIConnectionError
        openai.APITimeoutError = APITimeoutError
        openai.APIStatusError = APIStatusError
        sys.modules["openai"] = openai

    if "httpx" not in sys.modules:
        httpx = types.ModuleType("httpx")

        class Timeout:
            def __init__(self, *args: Any, **kwargs: Any) -> None:
                pass

        httpx.Timeout = Timeout
        sys.modules["httpx"] = httpx


def disable_llm_api_env() -> dict[str, str | None]:
    previous = {
        "SILICONFLOW_API_KEY": os.environ.get("SILICONFLOW_API_KEY"),
        "LLM_API_KEY": os.environ.get("LLM_API_KEY"),
    }
    os.environ["SILICONFLOW_API_KEY"] = ""
    os.environ["LLM_API_KEY"] = ""
    return previous


def restore_env(previous: dict[str, str | None]) -> None:
    for key, value in previous.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value
