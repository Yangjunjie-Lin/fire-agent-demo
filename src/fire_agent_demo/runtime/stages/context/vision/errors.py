"""Explicit failure types for the fail-closed visual observation provider."""

from __future__ import annotations


class VisionError(Exception):
    """Base class for deterministic vision-provider failures."""


class VisionInputError(VisionError):
    """The media is malformed, unsupported, or violates an input limit."""


class VisionPathSecurityError(VisionInputError):
    """The requested local path is outside the configured trust root."""


class VisionModelUnavailable(VisionError):
    """The configured detector cannot be loaded or is disabled."""


class VisionModelError(VisionError):
    """The detector returned an invalid result or failed during inference."""


class VisionTimeoutError(VisionError):
    """Inference exceeded the configured cooperative deadline."""


class VisionContractError(VisionError):
    """A normalized observation failed its strict JSON contract."""
