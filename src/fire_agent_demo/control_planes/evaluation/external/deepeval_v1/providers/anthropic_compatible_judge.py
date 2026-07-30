"""DeepEval adapter for an explicitly probed Anthropic Messages endpoint."""

from __future__ import annotations

import json
import os
from typing import Any
from urllib.parse import urlsplit

import httpx

from fire_agent_demo.shared.llm.contracts import redact_sensitive_text
from fire_agent_demo.shared.offline_guard import assert_offline_transport_allowed

try:
    from deepeval.models import DeepEvalBaseLLM
except ImportError:
    class DeepEvalBaseLLM:  # type: ignore[no-redef]
        """Import-safe placeholder when the optional dependency is absent."""


class MalformedJudgeJSONError(ValueError):
    status = "malformed_judge_json"


class AnthropicJudgeTransportError(RuntimeError):
    def __init__(self, error_type: str, *, retryable: bool = False) -> None:
        super().__init__(error_type)
        self.error_type = error_type
        self.retryable = retryable


def _normalize_base_url(value: str) -> str:
    parsed = urlsplit(value.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("missing or invalid DEEPEVAL_JUDGE_BASE_URL")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("DEEPEVAL_JUDGE_BASE_URL contains forbidden components")
    return value.strip().rstrip("/") + "/"


class AnthropicCompatibleJudge(DeepEvalBaseLLM):
    adapter = "anthropic_compatible"
    authority_markers = (
        "external_evaluator",
        "not_online_pipeline_stage",
        "not_action_authority",
    )

    def __init__(
        self,
        config: dict[str, Any],
        *,
        client: httpx.Client | Any | None = None,
        async_client: httpx.AsyncClient | Any | None = None,
        environment: dict[str, str] | None = None,
    ) -> None:
        self.config = dict(config)
        self.provider_id = str(config.get("provider_id") or "").strip()
        self.model_name = str(config.get("model") or "").strip()
        if not self.provider_id:
            raise ValueError("judge.provider_id must be explicit")
        if not self.model_name:
            raise ValueError("judge.model must be an explicit model ID")
        if float(config.get("temperature", -1)) != 0:
            raise ValueError("judge.temperature must remain 0")
        self._client = client
        self._async_client = async_client
        self._environment = environment
        self._api_key: str | None = None
        self.name = self.model_name
        self.model = client

    def load_model(self, *args: Any, **kwargs: Any) -> "AnthropicCompatibleJudge":
        assert_offline_transport_allowed("DeepEval Judge transport")
        del args, kwargs
        if self._client is not None and self._async_client is not None:
            return self
        env = os.environ if self._environment is None else self._environment
        api_key_env = str(self.config.get("api_key_env") or "DEEPEVAL_JUDGE_API_KEY")
        base_url_env = str(self.config.get("base_url_env") or "DEEPEVAL_JUDGE_BASE_URL")
        if api_key_env != "DEEPEVAL_JUDGE_API_KEY" or base_url_env != "DEEPEVAL_JUDGE_BASE_URL":
            raise ValueError("Anthropic Judge credentials must remain DEEPEVAL_JUDGE_* isolated")
        api_key = str(env.get(api_key_env) or "").strip()
        base_url_value = str(env.get(base_url_env) or "").strip()
        if not api_key:
            raise ValueError("missing API key environment variable: DEEPEVAL_JUDGE_API_KEY")
        base_url = _normalize_base_url(base_url_value)
        version = str(
            env.get("DEEPEVAL_JUDGE_ANTHROPIC_VERSION")
            or self.config.get("anthropic_version")
            or "2023-06-01"
        )
        timeout_seconds = float(self.config.get("timeout_seconds", 180))
        timeout = httpx.Timeout(
            connect=float(self.config.get("connect_timeout_seconds", 15)),
            read=timeout_seconds,
            write=float(self.config.get("write_timeout_seconds", 30)),
            pool=float(self.config.get("connect_timeout_seconds", 15)),
        )
        headers = {
            "x-api-key": api_key,
            "anthropic-version": version,
            "content-type": "application/json",
        }
        self._api_key = api_key
        self._client = self._client or httpx.Client(
            base_url=base_url, headers=headers, timeout=timeout
        )
        self._async_client = self._async_client or httpx.AsyncClient(
            base_url=base_url, headers=headers, timeout=timeout
        )
        self.model = self._client
        return self

    def get_model_name(self, *args: Any, **kwargs: Any) -> str:
        del args, kwargs
        return self.model_name

    def _body(self, prompt: str) -> dict[str, Any]:
        return {
            "model": self.model_name,
            "max_tokens": min(int(self.config.get("max_tokens", 128)), 128),
            "temperature": 0,
            "system": str(
                self.config.get("system")
                or "Return schema-valid JSON when the prompt requests JSON."
            ),
            "messages": [{"role": "user", "content": prompt}],
        }

    @staticmethod
    def _content(payload: Any) -> str:
        if not isinstance(payload, dict) or not isinstance(payload.get("content"), list):
            raise MalformedJudgeJSONError("malformed_judge_json")
        parts = [
            block.get("text")
            for block in payload["content"]
            if isinstance(block, dict) and block.get("type") == "text"
        ]
        if not parts or not all(isinstance(part, str) for part in parts):
            raise MalformedJudgeJSONError("malformed_judge_json")
        return "".join(parts)

    @staticmethod
    def _coerce(content: str, schema: Any) -> Any:
        if schema is None:
            return content
        try:
            text = content.strip()
            candidates = [text]
            if text.startswith("```"):
                fenced = text.splitlines()
                if fenced and fenced[0].lstrip().startswith("```"):
                    fenced = fenced[1:]
                if fenced and fenced[-1].strip() == "```":
                    fenced = fenced[:-1]
                candidates.append("\n".join(fenced).strip())
            start = text.find("{")
            end = text.rfind("}")
            if start >= 0 and end > start:
                candidates.append(text[start : end + 1])
            payload = None
            for candidate in candidates:
                try:
                    payload = json.loads(candidate)
                    break
                except json.JSONDecodeError:
                    continue
            if payload is None:
                raise ValueError("judge JSON was not parseable")
            if hasattr(schema, "model_validate"):
                return schema.model_validate(payload)
            return schema(**payload)
        except Exception as exc:  # JSON and Pydantic failures share one public class.
            raise MalformedJudgeJSONError("malformed_judge_json") from exc

    def generate(self, prompt: str, schema: Any = None, **kwargs: Any) -> Any:
        assert_offline_transport_allowed("DeepEval Judge transport")
        del kwargs
        if self._client is None:
            self.load_model()
        try:
            response = self._client.post("messages", json=self._body(prompt))
            response.raise_for_status()
            return self._coerce(self._content(response.json()), schema)
        except MalformedJudgeJSONError:
            raise
        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code
            error_type = (
                "authentication_failure"
                if status_code in {401, 403}
                else "rate_limit"
                if status_code == 429
                else "provider_error"
            )
            raise AnthropicJudgeTransportError(
                error_type,
                retryable=status_code == 429 or status_code >= 500,
            ) from exc
        except httpx.TimeoutException as exc:
            raise AnthropicJudgeTransportError("timeout", retryable=True) from exc
        except httpx.RequestError as exc:
            raise AnthropicJudgeTransportError(
                "connection_failure", retryable=True
            ) from exc
        except Exception as exc:
            raise RuntimeError(
                redact_sensitive_text(
                    f"Anthropic-compatible Judge request failed: {type(exc).__name__}",
                    secrets=(self._api_key or "",),
                )
            ) from exc

    async def a_generate(
        self,
        prompt: str,
        schema: Any = None,
        **kwargs: Any,
    ) -> Any:
        assert_offline_transport_allowed("DeepEval Judge transport")
        del kwargs
        if self._async_client is None:
            self.load_model()
        try:
            response = await self._async_client.post("messages", json=self._body(prompt))
            response.raise_for_status()
            return self._coerce(self._content(response.json()), schema)
        except MalformedJudgeJSONError:
            raise
        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code
            error_type = (
                "authentication_failure"
                if status_code in {401, 403}
                else "rate_limit"
                if status_code == 429
                else "provider_error"
            )
            raise AnthropicJudgeTransportError(
                error_type,
                retryable=status_code == 429 or status_code >= 500,
            ) from exc
        except httpx.TimeoutException as exc:
            raise AnthropicJudgeTransportError("timeout", retryable=True) from exc
        except httpx.RequestError as exc:
            raise AnthropicJudgeTransportError(
                "connection_failure", retryable=True
            ) from exc
        except Exception as exc:
            raise RuntimeError(
                redact_sensitive_text(
                    f"Anthropic-compatible Judge request failed: {type(exc).__name__}",
                    secrets=(self._api_key or "",),
                )
            ) from exc


__all__ = [
    "AnthropicCompatibleJudge",
    "AnthropicJudgeTransportError",
    "MalformedJudgeJSONError",
]
