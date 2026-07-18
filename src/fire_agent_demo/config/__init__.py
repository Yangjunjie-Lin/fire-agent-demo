"""Deprecated runtime-config import path."""

from fire_agent_demo.compatibility import warn_deprecated_import

warn_deprecated_import("fire_agent_demo.config", "fire_agent_demo.shared.config")

from fire_agent_demo.shared.config import (
    DEFAULT_RUNTIME_CONFIG_PATH,
    ExecutionConfig,
    RetrievalConfig,
    RiskConfig,
    RuntimeConfig,
    RuntimeConfigValidationError,
    SafeRouterConfig,
    SafetyConfig,
    canonical_config_json,
    config_fingerprint,
    load_runtime_config,
    validate_runtime_config,
    validate_runtime_config_dict,
)

__all__ = [
    "DEFAULT_RUNTIME_CONFIG_PATH",
    "ExecutionConfig",
    "RetrievalConfig",
    "RiskConfig",
    "RuntimeConfig",
    "RuntimeConfigValidationError",
    "SafeRouterConfig",
    "SafetyConfig",
    "canonical_config_json",
    "config_fingerprint",
    "load_runtime_config",
    "validate_runtime_config",
    "validate_runtime_config_dict",
]
