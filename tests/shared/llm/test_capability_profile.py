import pytest

from fire_agent_demo.shared.llm.capabilities import CapabilityProfile, profile_from_record


def test_profile_freezes_provider_specific_max_without_identity_claim() -> None:
    profile = profile_from_record(
        {
            "model_requested": "fixture-model",
            "variant_requested": "max",
            "protocol": "chat_completions",
            "parameter_binding": "extra_body",
            "token_limit_parameter": "max_completion_tokens",
            "supported": True,
            "provider_claimed_model_id": "proxy-alias",
        }
    )
    assert profile.token_limit_parameter == "max_completion_tokens"
    assert profile.reasoning_binding == "extra_body"
    assert profile.provider_identity_verified is False
    assert profile.to_safe_dict()["provider_identity_verified"] is False
    assert profile.to_safe_dict()["reasoning_binding"] == "extra_body"


def test_profile_from_record_accepts_reasoning_binding_and_mode_aliases() -> None:
    profile = profile_from_record(
        {
            "model_requested": "fixture-model",
            "variant_requested": "high",
            "protocol": "responses",
            "reasoning_binding": "responses_reasoning",
            "token_limit_parameter": "max_output_tokens",
            "temperature_mode": "omit",
            "store_mode": "store=false",
        }
    )
    assert profile.parameter_binding == "responses_reasoning"
    assert profile.token_limit_parameter == "max_output_tokens"
    assert profile.temperature_supported is False
    assert profile.supports_store is True


def test_max_output_tokens_rejected_for_chat_completions() -> None:
    with pytest.raises(ValueError, match="max_output_tokens"):
        CapabilityProfile(
            profile_id="bad",
            protocol="chat_completions",
            token_limit_parameter="max_output_tokens",
        )
