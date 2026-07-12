"""Strict required-validator helpers for freeze orchestration."""

from __future__ import annotations

from typing import Any

# Resource-experiment validators that are optional unless explicitly required.
RESOURCE_EXPERIMENT_VALIDATOR_KEYS: tuple[str, ...] = (
    "resource_manifest_validation_passed",
    "runtime_config_validation_passed",
    "experiment_manifest_validation_passed",
    "performance_integrity_passed",
    "effective_experiment_contract_passed",
)

# Always-required freeze validators (None / missing / False all fail).
CORE_VALIDATOR_KEYS: tuple[str, ...] = (
    "head_consistency_passed",
    "interop_runner_leakage_scan_passed",
    "mock_formal_isolation_passed",
    "all_reports_synced",
    "all_checksums_valid",
)


def required_validator_passed(value: Any) -> bool:
    """Return True only when a required validator flag is strictly True.

    ``None`` (not_applicable / skipped) and ``False`` both fail for required
    validators. Never use ``value is not False`` for required checks.
    """
    return value is True


def resource_validators_ok(
    validator_results: dict[str, Any],
    *,
    resource_experiment_required: bool,
) -> bool:
    """Evaluate resource-experiment validator flags under the freeze policy.

    When ``resource_experiment_required`` is True, every resource flag must be
    strictly True (None fails). When False, None is allowed as not_applicable;
    False still fails.
    """
    for key in RESOURCE_EXPERIMENT_VALIDATOR_KEYS:
        value = validator_results.get(key)
        if resource_experiment_required:
            if not required_validator_passed(value):
                return False
        elif value is False:
            return False
    return True


def core_validators_ok(validator_results: dict[str, Any]) -> bool:
    """All core freeze validators must be strictly True."""
    return all(
        required_validator_passed(validator_results.get(key))
        for key in CORE_VALIDATOR_KEYS
    )
