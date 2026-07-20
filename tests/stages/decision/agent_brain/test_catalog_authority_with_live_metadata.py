from fire_agent_demo.shared.llm.capabilities import CapabilityProfile


def test_live_metadata_cannot_upgrade_model_identity() -> None:
    profile = CapabilityProfile(
        profile_id="fixture",
        provider_claimed_model_id="official-looking-alias",
        provider_identity_verified=True,
    )
    assert profile.to_safe_dict()["provider_identity_verified"] is False
