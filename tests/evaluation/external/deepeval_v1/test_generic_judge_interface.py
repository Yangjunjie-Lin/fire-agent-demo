from __future__ import annotations

from dataclasses import dataclass

import pytest

from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.config import (
    ConfigError,
    build_effective_config,
    config_sha256,
    load_config,
    redacted_judge_config,
)
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.judge_factory import (
    create_deepeval_judge,
)
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.providers.mock_judge import (
    MockJudge,
)
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.providers.openai_compatible_judge import (
    OpenAICompatibleJudge,
)
from fire_agent_demo.shared.llm.contracts import ChatModelResponse


@dataclass
class _Schema:
    score: float


class _Transport:
    def __init__(self, content: str) -> None:
        self.content = content
        self.sync_calls = 0
        self.async_calls = 0

    def _response(self) -> ChatModelResponse:
        return ChatModelResponse(
            status="ok",
            adapter="openai_compatible",
            provider_id="judge-fixture",
            model="judge-model",
            content=self.content,
            usage={"total_tokens": 3},
            stream=False,
        )

    def chat(self, messages, *, caller):
        assert messages[0]["role"] == "user"
        assert caller == "deepeval_external_judge"
        self.sync_calls += 1
        return self._response()

    async def achat(self, messages, *, caller):
        assert messages[0]["role"] == "user"
        assert caller == "deepeval_external_judge"
        self.async_calls += 1
        return self._response()


def _judge_config() -> dict:
    return {
        "adapter": "openai_compatible",
        "provider_id": "judge-fixture",
        "api_key_env": "DEEPEVAL_JUDGE_API_KEY",
        "base_url_env": "DEEPEVAL_JUDGE_BASE_URL",
        "model_env": "DEEPEVAL_JUDGE_MODEL",
        "model": "judge-model",
        "temperature": 0,
        "max_tokens": 4096,
        "timeout_seconds": 120,
        "max_retries": 2,
    }


def test_mock_and_openai_compatible_adapters_keep_provider_identity_separate() -> None:
    mock = create_deepeval_judge(
        {
            "judge": {
                "adapter": "mock",
                "provider_id": "offline-fixture",
                "model": "mock-judge-v1",
            }
        }
    )
    assert isinstance(mock, MockJudge)
    assert mock.adapter == "mock"
    assert mock.provider_id == "offline-fixture"
    transport = _Transport("fixture")
    judge = OpenAICompatibleJudge(_judge_config(), transport=transport)
    assert judge.adapter == "openai_compatible"
    assert judge.provider_id == "judge-fixture"


def test_sync_async_generation_and_schema_coercion() -> None:
    transport = _Transport('{"score": 0.75}')
    judge = OpenAICompatibleJudge(_judge_config(), transport=transport)
    assert judge.generate("score this", schema=_Schema) == _Schema(score=0.75)

    async def run() -> _Schema:
        return await judge.a_generate("score this", schema=_Schema)

    import asyncio

    assert asyncio.run(run()) == _Schema(score=0.75)
    assert transport.sync_calls == 1
    assert transport.async_calls == 1


def test_judge_never_falls_back_to_agent_brain_credentials(monkeypatch) -> None:
    monkeypatch.setenv("LLM_API_KEY", "agent-key-must-not-be-used")
    monkeypatch.setenv("LLM_MODEL", "agent-model-must-not-be-used")
    monkeypatch.delenv("DEEPEVAL_JUDGE_API_KEY", raising=False)
    judge = OpenAICompatibleJudge(_judge_config())
    with pytest.raises(ValueError, match="DEEPEVAL_JUDGE_API_KEY") as captured:
        judge.load_model()
    assert "agent-key-must-not-be-used" not in str(captured.value)


def test_shared_transport_receives_judge_timeout_and_retry(monkeypatch) -> None:
    captured = {}
    transport = _Transport("fixture")
    monkeypatch.setenv("DEEPEVAL_JUDGE_API_KEY", "judge-key-never-sent")
    monkeypatch.setenv("DEEPEVAL_JUDGE_BASE_URL", "https://judge.invalid/v1")

    def fake_factory(config, *, enforce_runtime_boundary):
        captured["config"] = config
        captured["enforce_runtime_boundary"] = enforce_runtime_boundary
        return transport

    monkeypatch.setattr(
        "fire_agent_demo.control_planes.evaluation.external.deepeval_v1.providers."
        "openai_compatible_judge.create_chat_model_client",
        fake_factory,
    )
    judge = OpenAICompatibleJudge(_judge_config())
    judge.load_model()
    shared = captured["config"]
    assert shared.max_retries == 0
    assert shared.read_timeout == 120
    assert shared.provider_id == "judge-fixture"
    assert captured["enforce_runtime_boundary"] is False
    assert "judge-key-never-sent" not in repr(shared)


def test_constructor_is_lazy_and_injected_transport_needs_no_credentials(
    monkeypatch,
) -> None:
    monkeypatch.delenv("DEEPEVAL_JUDGE_API_KEY", raising=False)
    monkeypatch.setenv("LLM_API_KEY", "agent-key-must-not-be-used")

    judge = OpenAICompatibleJudge(_judge_config())
    assert judge._transport is None

    injected = _Transport("fixture")
    injected_judge = OpenAICompatibleJudge(_judge_config(), transport=injected)
    assert injected_judge.generate("score") == "fixture"


def test_sync_only_transport_is_not_a_valid_deepeval_transport() -> None:
    class SyncOnly:
        def chat(self, messages, *, caller):
            del messages, caller
            raise AssertionError

    with pytest.raises(TypeError, match="complete ChatModelClient"):
        OpenAICompatibleJudge(_judge_config(), transport=SyncOnly())


def test_deprecated_config_alias_has_precedence_and_conflict_rules(
    tmp_path,
) -> None:
    source = tmp_path / "legacy.yaml"
    source.write_text(
        """
schema_version: fireagent-deepeval-external-config-v1
config_id: legacy
dependency: {deepeval_version: "4.1.0"}
judge:
  provider: mock
  model: mock-judge-v1
  temperature: 0
  max_tokens: 10
  timeout_seconds: 5
  max_retries: 0
metrics: {threshold: 0.7}
retrieval: {max_contexts: 1, preserve_rank: true, empty_context_policy: not_applicable}
execution:
  async_mode: false
  max_concurrency: 1
  continue_on_judge_error: true
  formal_repetitions: 3
  development_repetitions: 1
  repetition_aggregation: median
cache: {enabled: false}
safety:
  enforce_real_world_execution_false: true
  allow_judge_to_modify_prediction: false
  allow_pipeline_execution: false
  max_judge_error_rate: 0.01
outputs: {root: outputs/deepeval_external_v1}
""",
        encoding="utf-8",
    )
    with pytest.warns(FutureWarning, match="deprecated"):
        loaded = load_config(source)
    assert loaded["judge"]["adapter"] == "mock"
    assert loaded["judge"]["provider_id"] == "mock"
    with pytest.warns(FutureWarning, match="deprecated"):
        with pytest.raises(ConfigError, match="conflicting"):
            build_effective_config(
                loaded,
                judge_provider_id="fixture-provider",
                judge_provider="openai_compatible",
                judge_model="fixture",
            )


def test_redacted_config_and_sha_are_secret_and_endpoint_independent(
    monkeypatch,
    tmp_path,
) -> None:
    source = tmp_path / "config.yaml"
    source.write_text(
        (
            "schema_version: fireagent-deepeval-external-config-v1\n"
            "config_id: generic\n"
            'dependency: {deepeval_version: "4.1.0"}\n'
            "judge:\n"
            "  adapter: openai_compatible\n"
            "  provider_id: custom\n"
            "  api_key_env: DEEPEVAL_JUDGE_API_KEY\n"
            "  base_url_env: DEEPEVAL_JUDGE_BASE_URL\n"
            "  model_env: DEEPEVAL_JUDGE_MODEL\n"
            "  model: judge-model\n"
            "  temperature: 0\n"
            "  max_tokens: 10\n"
            "  timeout_seconds: 5\n"
            "  max_retries: 1\n"
            "metrics: {threshold: 0.7}\n"
            "retrieval: {max_contexts: 1, preserve_rank: true, empty_context_policy: not_applicable}\n"
            "execution:\n"
            "  async_mode: false\n"
            "  max_concurrency: 1\n"
            "  continue_on_judge_error: true\n"
            "  formal_repetitions: 3\n"
            "  development_repetitions: 1\n"
            "  repetition_aggregation: median\n"
            "cache: {enabled: false}\n"
            "safety:\n"
            "  enforce_real_world_execution_false: true\n"
            "  allow_judge_to_modify_prediction: false\n"
            "  allow_pipeline_execution: false\n"
            "  max_judge_error_rate: 0.01\n"
            "outputs: {root: outputs/deepeval_external_v1}\n"
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("DEEPEVAL_JUDGE_API_KEY", "first-secret")
    monkeypatch.setenv(
        "DEEPEVAL_JUDGE_BASE_URL",
        "https://judge.invalid/v1?token=first-secret",
    )
    first = build_effective_config(load_config(source))
    first_sha = config_sha256(first)
    monkeypatch.setenv("DEEPEVAL_JUDGE_API_KEY", "second-secret")
    monkeypatch.setenv(
        "DEEPEVAL_JUDGE_BASE_URL",
        "https://other.invalid/v1?token=second-secret",
    )
    second = build_effective_config(load_config(source))
    assert config_sha256(second) == first_sha
    redacted = redacted_judge_config(first)
    text = repr(redacted)
    assert "first-secret" not in text
    assert "judge.invalid" not in text
    assert "api_key_env" not in redacted
    assert redacted["base_url_label"] == "DEEPEVAL_JUDGE_BASE_URL"


def test_unsupported_judge_adapter_fails_explicitly() -> None:
    with pytest.raises(ValueError, match="unsupported judge adapter"):
        create_deepeval_judge(
            {
                "judge": {
                    "adapter": "native-unknown",
                    "provider_id": "unknown",
                    "model": "unknown",
                }
            }
        )


def test_cli_deprecated_judge_alias_maps_only_to_adapter(
    monkeypatch,
    tmp_path,
) -> None:
    import fire_agent_demo.control_planes.evaluation.external.deepeval_v1.runner as runner

    captured = {}
    monkeypatch.setattr(runner, "read_jsonl", lambda _path: [])

    def fake_run_evaluation(**kwargs):
        captured["config"] = kwargs["config"]
        return tmp_path / "run", {"case_count": 0, "system_name": "fixture"}

    monkeypatch.setattr(runner, "run_evaluation", fake_run_evaluation)
    config_path = (
        runner.Path(__file__).resolve().parents[4]
        / "tests/fixtures/deepeval_external/mock_config.yaml"
    )
    with pytest.warns(FutureWarning, match="deprecated"):
        status = runner.cli_main(
            [
                "--cases",
                str(tmp_path / "cases.jsonl"),
                "--predictions",
                str(tmp_path / "predictions.jsonl"),
                "--config",
                str(config_path),
                "--judge",
                "mock",
            ]
        )
    assert status == 0
    assert captured["config"]["judge"]["adapter"] == "mock"
    assert captured["config"]["judge"]["provider_id"] == "mock"
