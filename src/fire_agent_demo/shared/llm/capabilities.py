"""Frozen provider capability profiles for live-model experiments.

Profiles are deliberately compact and public: they contain no credentials or
raw endpoint values.  A probe chooses one binding before a matrix run and the
transport consumes that frozen choice without probing again.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping


@dataclass(frozen=True, slots=True)
class CapabilityProfile:
    profile_id: str
    model_requested: str = ""
    variant_requested: str = ""
    protocol: str = "chat_completions"
    parameter_binding: str = "none"
    token_limit_parameter: str = "max_tokens"
    supports_store: bool = False
    temperature_supported: bool = True
    provider_claimed_model_id: str | None = None
    provider_identity_verified: bool = False
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.protocol not in {"chat_completions", "responses"}:
            raise ValueError("capability profile protocol must be chat_completions or responses")
        if self.parameter_binding not in {"none", "top_level", "extra_body", "responses_reasoning"}:
            raise ValueError("unsupported capability profile parameter_binding")
        if self.token_limit_parameter not in {"max_tokens", "max_completion_tokens"}:
            raise ValueError("unsupported capability profile token_limit_parameter")
        object.__setattr__(self, "metadata", dict(self.metadata))

    @classmethod
    def from_mapping(cls, payload: Mapping[str, Any]) -> "CapabilityProfile":
        data = dict(payload)
        profile_id = str(data.pop("profile_id", data.pop("capability_profile_id", "")) or "")
        if not profile_id:
            raise ValueError("capability profile requires profile_id")
        return cls(profile_id=profile_id, **data)

    def to_safe_dict(self) -> dict[str, Any]:
        return {
            "profile_id": self.profile_id,
            "model_requested": self.model_requested,
            "variant_requested": self.variant_requested,
            "protocol": self.protocol,
            "parameter_binding": self.parameter_binding,
            "token_limit_parameter": self.token_limit_parameter,
            "supports_store": self.supports_store,
            "temperature_supported": self.temperature_supported,
            "provider_claimed_model_id": self.provider_claimed_model_id,
            "provider_identity_verified": False,
            "metadata": dict(self.metadata),
        }


def profile_from_record(record: Mapping[str, Any]) -> CapabilityProfile:
    """Build a profile from one frozen probe record."""

    return CapabilityProfile.from_mapping(
        {
            "profile_id": record.get("capability_profile_id")
            or record.get("profile_id")
            or f"{record.get('model_requested', '')}:{record.get('variant_requested', '')}",
            "model_requested": record.get("model_requested", ""),
            "variant_requested": record.get("variant_requested", ""),
            "protocol": record.get("protocol", "chat_completions"),
            "parameter_binding": record.get("parameter_binding", "none"),
            "token_limit_parameter": record.get("token_limit_parameter", "max_tokens"),
            "supports_store": bool(record.get("supports_store", False)),
            "temperature_supported": bool(record.get("temperature_supported", True)),
            "provider_claimed_model_id": record.get("provider_claimed_model_id"),
            "provider_identity_verified": False,
            "metadata": {"source": "frozen_probe"},
        }
    )


__all__ = ["CapabilityProfile", "profile_from_record"]
