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
    assert profile.provider_identity_verified is False
    assert profile.to_safe_dict()["provider_identity_verified"] is False
