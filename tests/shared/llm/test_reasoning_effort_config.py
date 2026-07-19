from fire_agent_demo.shared.llm.config import load_chat_model_config


def test_reasoning_effort_is_explicit_and_safe_metadata_is_redacted() -> None:
    config = load_chat_model_config(
        environment={
            "LLM_API_KEY": "agent-secret-fixture",
            "LLM_MODEL": "fixture-model",
            "LLM_REASONING_EFFORT": "high",
            "LLM_STORE": "false",
        }
    )
    assert config is not None
    assert config.reasoning_effort == "high"
    assert config.store is False
    assert "agent-secret-fixture" not in repr(config.to_safe_dict())


def test_reasoning_effort_is_not_invented() -> None:
    config = load_chat_model_config(
        environment={"LLM_API_KEY": "agent-secret-fixture", "LLM_MODEL": "fixture-model"}
    )
    assert config is not None
    assert config.reasoning_effort is None
