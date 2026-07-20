from fire_agent_demo.shared.llm.config import load_chat_model_config


def test_agent_cannot_read_judge_key() -> None:
    config = load_chat_model_config(
        environment={
            "DEEPEVAL_JUDGE_API_KEY": "judge-secret",
            "LLM_MODEL": "agent-model",
        }
    )
    assert config is None


def test_judge_prefix_does_not_enter_agent_safe_metadata() -> None:
    config = load_chat_model_config(
        environment={"LLM_API_KEY": "agent-secret", "LLM_MODEL": "agent-model"}
    )
    assert config is not None
    text = repr(config.to_safe_dict())
    assert "DEEPEVAL_JUDGE_API_KEY" not in text
    assert "agent-secret" not in text
