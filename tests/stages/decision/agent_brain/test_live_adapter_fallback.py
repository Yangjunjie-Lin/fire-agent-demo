from fire_agent_demo.shared.llm.config import load_chat_model_config


def test_live_adapter_is_unconfigured_without_agent_credentials() -> None:
    assert load_chat_model_config(environment={"LLM_MODEL": "fixture-model"}) is None
