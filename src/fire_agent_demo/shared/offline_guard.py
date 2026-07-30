"""Process-wide guard for deterministic A-CHAM method reproduction.

The guard is intentionally checked at transport call sites as well as during
configuration.  This makes an accidental test or script invocation fail before
it can emit a paid/network request.
"""

from __future__ import annotations

import os
from collections.abc import Mapping


OFFLINE_METHOD_REPRODUCTION_ENV = "FIREAGENT_OFFLINE_METHOD_REPRODUCTION"


def _enabled(value: object) -> bool:
    normalized = str(value or "").strip().casefold()
    if normalized in {"", "0", "false", "no", "off"}:
        return False
    if normalized in {"1", "true", "yes", "on"}:
        return True
    raise ValueError(
        f"{OFFLINE_METHOD_REPRODUCTION_ENV} must be a boolean environment value"
    )


def offline_method_reproduction_enabled(
    environment: Mapping[str, str] | None = None,
) -> bool:
    env = os.environ if environment is None else environment
    return _enabled(env.get(OFFLINE_METHOD_REPRODUCTION_ENV))


def assert_offline_transport_allowed(
    transport: str,
    *,
    environment: Mapping[str, str] | None = None,
) -> None:
    """Raise before any LLM, Judge, or remote-embedding transport is used."""

    if offline_method_reproduction_enabled(environment):
        raise RuntimeError(
            f"{transport} is prohibited while "
            f"{OFFLINE_METHOD_REPRODUCTION_ENV}=1"
        )


__all__ = [
    "OFFLINE_METHOD_REPRODUCTION_ENV",
    "assert_offline_transport_allowed",
    "offline_method_reproduction_enabled",
]
