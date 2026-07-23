"""DeepEval wrapper over the shared OpenAI-compatible chat transport."""

from __future__ import annotations

from dataclasses import replace
import json
from typing import Any

from fire_agent_demo.shared.llm.config import load_named_openai_compatible_config
from fire_agent_demo.shared.llm.contracts import ChatModelClient
from fire_agent_demo.shared.llm.factory import create_chat_model_client
from fire_agent_demo.shared.offline_guard import assert_offline_transport_allowed

try:
    from deepeval.models import DeepEvalBaseLLM
except ImportError:
    class DeepEvalBaseLLM:  # type: ignore[no-redef]
        """Import-safe placeholder when the optional dependency is absent."""


class MalformedJudgeJSONError(ValueError):
    """Judge output was not valid JSON for the requested schema."""

    status = "malformed_judge_json"


class OpenAICompatibleJudge(DeepEvalBaseLLM):
    adapter = "openai_compatible"
    authority_markers = (
        "external_evaluator",
        "not_online_pipeline_stage",
        "not_action_authority",
    )

    def __init__(
        self,
        config: dict[str, Any],
        *,
        transport: ChatModelClient | None = None,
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
        if transport is not None and not isinstance(transport, ChatModelClient):
            raise TypeError(
                "judge transport must satisfy the complete ChatModelClient contract"
            )
        self._transport = transport
        # DeepEvalBaseLLM.__init__ eagerly calls load_model(). Avoid it so
        # credentials and SDK transports remain strictly lazy.
        self.name = self.model_name
        self.model = transport

    def load_model(self, *args: Any, **kwargs: Any) -> "OpenAICompatibleJudge":
        assert_offline_transport_allowed("DeepEval Judge transport")
        del args, kwargs
        if self._transport is None:
            shared_config = load_named_openai_compatible_config(
                self.config,
                configuration_source="deepeval_judge",
            )
            # judge.max_retries is evaluator-owned. The SDK transport must not
            # introduce a second retry layer and multiply paid requests.
            shared_config = replace(shared_config, max_retries=0)
            self._transport = create_chat_model_client(
                shared_config,
                enforce_runtime_boundary=False,
            )
        self.model = self._transport
        return self

    def get_model_name(self, *args: Any, **kwargs: Any) -> str:
        del args, kwargs
        return self.model_name

    @staticmethod
    def _coerce(content: str, schema: Any) -> Any:
        if schema is None:
            return content
        try:
            payload = json.loads(content)
            if hasattr(schema, "model_validate"):
                return schema.model_validate(payload)
            return schema(**payload)
        except Exception as exc:  # JSON/Pydantic errors are one public category.
            raise MalformedJudgeJSONError("malformed_judge_json") from exc

    def generate(self, prompt: str, schema: Any = None, **kwargs: Any) -> Any:
        assert_offline_transport_allowed("DeepEval Judge transport")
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
        assert_offline_transport_allowed("DeepEval Judge transport")
        del kwargs
        if self._transport is None:
            self.load_model()
        response = await self._transport.achat(
            [{"role": "user", "content": prompt}],
            caller="deepeval_external_judge",
        )
        return self._coerce(response.content, schema)


__all__ = ["MalformedJudgeJSONError", "OpenAICompatibleJudge"]
