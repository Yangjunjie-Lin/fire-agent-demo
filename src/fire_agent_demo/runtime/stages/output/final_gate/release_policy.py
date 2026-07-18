"""Release policy loading owned by the Release Assurance Gate.

The policy bundle itself is shared presentation/release configuration loaded via
the Proof-Carrying Composer policy module. This module remains the Final Gate
import path for release-side callers.
"""

from __future__ import annotations

from fire_agent_demo.runtime.stages.output.composer.policy import (
    DEFAULT_POLICY_PATH,
    LEGACY_POLICY_PATH,
    POLICY_SCHEMA_PATH,
    load_composer_policy,
)

__all__ = [
    "DEFAULT_POLICY_PATH",
    "LEGACY_POLICY_PATH",
    "POLICY_SCHEMA_PATH",
    "load_composer_policy",
]
