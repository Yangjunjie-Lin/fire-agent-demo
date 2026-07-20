from fire_agent_demo.shared.llm.capabilities import CapabilityProfile


def test_variant_binding_is_frozen_to_exact_requested_variant() -> None:
    profile = CapabilityProfile(
        profile_id="fixture:high:top_level",
        model_requested="fixture",
        variant_requested="high",
        parameter_binding="top_level",
    )
    assert profile.variant_requested == "high"
    assert profile.parameter_binding == "top_level"
