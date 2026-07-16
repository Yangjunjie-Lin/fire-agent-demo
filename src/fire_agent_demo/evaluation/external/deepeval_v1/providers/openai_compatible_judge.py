"""Explicit OpenAI-compatible DeepEval Judge with secret-safe configuration."""

from __future__ import annotations

import json
import os
from typing import Any

try:
    from deepeval.models import DeepEvalBaseLLM
except ImportError:
    class DeepEvalBaseLLM:  # type: ignore[no-redef]
        """Import-safe placeholder when the optional dependency is absent."""


class OpenAICompatibleJudge(DeepEvalBaseLLM):
    provider = "openai_compatible"

    def __init__(self, config: dict[str, Any]) -> None:
        self.config = dict(config)
        self.model_name = str(config.get("model") or "").strip()
        if not self.model_name:
            raise ValueError("judge.model must be an explicit model ID")
        self.api_key_env = str(config.get("api_key_env") or "DEEPEVAL_JUDGE_API_KEY")
        self.base_url_env = str(config.get("base_url_env") or "DEEPEVAL_JUDGE_BASE_URL")
        self._client: Any = None
        self._async_client: Any = None
        try:
            super().__init__(model=self.model_name)
        except TypeError:
            try:
                super().__init__(self.model_name)
            except TypeError:
                super().__init__()

    def _credentials(self) -> tuple[str, str | None]:
        key = os.environ.get(self.api_key_env, "")
        if not key:
            raise RuntimeError(f"missing Judge API key environment variable: {self.api_key_env}")
        return key, os.environ.get(self.base_url_env) or None

    def load_model(self, *args: Any, **kwargs: Any) -> "OpenAICompatibleJudge":
        del args, kwargs
        try:
            from openai import AsyncOpenAI, OpenAI
        except ImportError as exc:
            raise RuntimeError("the openai package is required for the configured Judge") from exc
        key, base_url = self._credentials()
        self._client = OpenAI(api_key=key, base_url=base_url, max_retries=0)
        self._async_client = AsyncOpenAI(api_key=key, base_url=base_url, max_retries=0)
        return self

    def get_model_name(self, *args: Any, **kwargs: Any) -> str:
        del args, kwargs
        return self.model_name

    def _request_args(self, prompt: str) -> dict[str, Any]:
        return {
            "model": self.model_name,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": float(self.config.get("temperature", 0)),
            "max_tokens": int(self.config.get("max_tokens", 4096)),
            "timeout": float(self.config.get("timeout_seconds", 120)),
        }

    @staticmethod
    def _coerce(content: str, schema: Any) -> Any:
        if schema is None:
            return content
        payload = json.loads(content)
        if hasattr(schema, "model_validate"):
            return schema.model_validate(payload)
        return schema(**payload)

    def generate(self, prompt: str, schema: Any = None, **kwargs: Any) -> Any:
        del kwargs
        if self._client is None:
            self.load_model()
        response = self._client.chat.completions.create(**self._request_args(prompt))
        content = response.choices[0].message.content or ""
        return self._coerce(content, schema)

    async def a_generate(self, prompt: str, schema: Any = None, **kwargs: Any) -> Any:
        del kwargs
        if self._async_client is None:
            self.load_model()
        response = await self._async_client.chat.completions.create(**self._request_args(prompt))
        content = response.choices[0].message.content or ""
        return self._coerce(content, schema)
