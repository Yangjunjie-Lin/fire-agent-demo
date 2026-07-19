"""Paid-run confirmation helpers shared across planes."""
from __future__ import annotations

import os
from typing import Mapping


def paid_run_confirmed(
    explicit_confirmation: bool,
    environment: Mapping[str, str] | None = None,
) -> bool:
    env = os.environ if environment is None else environment
    configured = str(env.get("LIVE_API_CONFIRM_PAID_RUN", "")).strip().lower()
    return explicit_confirmation or configured in {"1", "true", "yes", "on"}


def require_paid_run_confirmation(
    explicit_confirmation: bool,
    environment: Mapping[str, str] | None = None,
) -> None:
    if not paid_run_confirmed(explicit_confirmation, environment):
        raise RuntimeError("paid_run_confirmation_required")


__all__ = ["paid_run_confirmed", "require_paid_run_confirmation"]
