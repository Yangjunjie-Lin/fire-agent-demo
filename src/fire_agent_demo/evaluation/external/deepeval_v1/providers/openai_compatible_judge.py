"""DeepEval wrapper over the shared OpenAI-compatible chat transport."""

from __future__ import annotations

import json
from typing import Any

from fire_agent_demo.llm.config import load_named_openai_compatible_config
from fire_agent_demo.llm.factory import create_chat_model_client

try:
    from deepeval.models import DeepEvalBaseLLM
except ImportError:
    class DeepEvalBaseLLM:  # type: ignore[no-redef]
        """Import-safe placeholder when the optional dependency is absent."""


class OpenAICompatibleJudge(DeepEvalBaseLLM):
    adapter = "openai_compatible"

    def __init__(
        self,
        config: dict[str, Any],
        *,
        transport: Any = None,
    ) -> None:
        self.config = dict(config)
        self.provider_id = str(config.get("provider_id") or "").strip()
        if not self.provider_id:
            raise ValueError("judge.provider_id must be explicit")
        self.model_name = str(config.get("model") or "").strip()
        if not self.model_name:
            raise ValueError("judge.model must be an explicit model ID")
        if float(config.get("temperature", -1)) != 0:
            raise ValueError("judge.temperature must remain 0")
        self._transport = transport
        try:
            super().__init__(model=self.model_name)
        except TypeError:
            try:
                super().__init__(self.model_name)
            except TypeError:
                super().__init__()

    def load_model(self, *args: Any, **kwargs: Any) -> "OpenAICompatibleJudge":
        del args, kwargs
        if self._transport is None:
            shared_config = load_named_openai_compatible_config(
                self.config,
                configuration_source="deepeval_judge",
            )
            self._transport = create_chat_model_client(
                shared_config,
                enforce_runtime_boundary=False,
            )
        return self

    def get_model_name(self, *args: Any, **kwargs: Any) -> str:
        del args, kwargs
        return self.model_name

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
        if self._transport is None:
            self.load_model()
        response = self._transport.chat(
            [{"role": "user", "content": prompt}],
            caller="deepeval_external_judge",
        )
        return self._coerce(response.content, schema)

    async def a_generate(
        self,
        prompt: str,
        schema: Any = None,
        **kwargs: Any,
    ) -> Any:
        del kwargs
        if self._transport is None:
            self.load_model()
        response = await self._transport.achat(
            [{"role": "user", "content": prompt}],
            caller="deepeval_external_judge",
        )
        return self._coerce(response.content, schema)


__all__ = ["OpenAICompatibleJudge"]
