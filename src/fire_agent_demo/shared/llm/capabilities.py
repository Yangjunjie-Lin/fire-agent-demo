"""Frozen provider capability profiles for live-model experiments.

Profiles are deliberately compact and public: they contain no credentials or
raw endpoint values.  A probe chooses one binding before a matrix run and the
transport consumes that frozen choice without probing again.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping


_TOKEN_LIMIT_PARAMETERS = frozenset(
    {"max_tokens", "max_completion_tokens", "max_output_tokens"}
)
_PARAMETER_BINDINGS = frozenset(
    {"none", "top_level", "extra_body", "responses_reasoning"}
)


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
        if self.parameter_binding not in _PARAMETER_BINDINGS:
            raise ValueError("unsupported capability profile parameter_binding")
        if self.token_limit_parameter not in _TOKEN_LIMIT_PARAMETERS:
            raise ValueError("unsupported capability profile token_limit_parameter")
        if (
            self.token_limit_parameter == "max_output_tokens"
            and self.protocol != "responses"
        ):
            raise ValueError("max_output_tokens is only valid for responses protocol")
        object.__setattr__(self, "metadata", dict(self.metadata))

    @property
    def reasoning_binding(self) -> str:
        """Alias for ``parameter_binding`` used by probe records."""

        return self.parameter_binding

    @classmethod
    def from_mapping(cls, payload: Mapping[str, Any]) -> "CapabilityProfile":
        data = dict(payload)
        profile_id = str(data.pop("profile_id", data.pop("capability_profile_id", "")) or "")
        if not profile_id:
            raise ValueError("capability profile requires profile_id")
        if "parameter_binding" not in data and "reasoning_binding" in data:
            data["parameter_binding"] = data.pop("reasoning_binding")
        else:
            data.pop("reasoning_binding", None)
        # Probe-only presentation fields are mapped by profile_from_record.
        data.pop("temperature_mode", None)
        data.pop("store_mode", None)
        data.pop("supported", None)
        return cls(profile_id=profile_id, **{
            key: value
            for key, value in data.items()
            if key
            in {
                "model_requested",
                "variant_requested",
                "protocol",
                "parameter_binding",
                "token_limit_parameter",
                "supports_store",
                "temperature_supported",
                "provider_claimed_model_id",
                "provider_identity_verified",
                "metadata",
            }
        })

    def to_safe_dict(self) -> dict[str, Any]:
        return {
            "profile_id": self.profile_id,
            "model_requested": self.model_requested,
            "variant_requested": self.variant_requested,
            "protocol": self.protocol,
            "parameter_binding": self.parameter_binding,
            "reasoning_binding": self.reasoning_binding,
            "token_limit_parameter": self.token_limit_parameter,
            "supports_store": self.supports_store,
            "temperature_supported": self.temperature_supported,
            "provider_claimed_model_id": self.provider_claimed_model_id,
            "provider_identity_verified": False,
            "metadata": dict(self.metadata),
        }


def _temperature_supported_from_record(record: Mapping[str, Any]) -> bool:
    if "temperature_supported" in record:
        return bool(record.get("temperature_supported"))
    mode = str(record.get("temperature_mode") or "temperature=0")
    return mode != "omit"


def _supports_store_from_record(record: Mapping[str, Any]) -> bool:
    if "supports_store" in record:
        return bool(record.get("supports_store"))
    mode = str(record.get("store_mode") or "omit")
    return mode == "store=false"


def profile_from_record(record: Mapping[str, Any]) -> CapabilityProfile:
    """Build a profile from one frozen probe record."""

    binding = record.get("parameter_binding")
    if binding is None:
        binding = record.get("reasoning_binding", "none")
    return CapabilityProfile.from_mapping(
        {
            "profile_id": record.get("capability_profile_id")
            or record.get("profile_id")
            or f"{record.get('model_requested', '')}:{record.get('variant_requested', '')}",
            "model_requested": record.get("model_requested", ""),
            "variant_requested": record.get("variant_requested", ""),
            "protocol": record.get("protocol", "chat_completions"),
            "parameter_binding": binding or "none",
            "token_limit_parameter": record.get("token_limit_parameter", "max_tokens"),
            "supports_store": _supports_store_from_record(record),
            "temperature_supported": _temperature_supported_from_record(record),
            "provider_claimed_model_id": record.get("provider_claimed_model_id"),
            "provider_identity_verified": False,
            "metadata": {"source": "frozen_probe"},
        }
    )


__all__ = ["CapabilityProfile", "profile_from_record"]
