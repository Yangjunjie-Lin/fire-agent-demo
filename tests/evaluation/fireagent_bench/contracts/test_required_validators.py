"""Contract tests for required vs optional freeze validator flags."""

from __future__ import annotations

from fire_agent_demo.control_planes.evaluation.freeze.required_validators import (
    CORE_VALIDATOR_KEYS,
    RESOURCE_EXPERIMENT_VALIDATOR_KEYS,
    core_validators_ok,
    required_validator_passed,
    resource_validators_ok,
)


def test_required_validator_passed_only_true():
    assert required_validator_passed(True) is True
    assert required_validator_passed(False) is False
    assert required_validator_passed(None) is False
    assert required_validator_passed("true") is False
    assert required_validator_passed(1) is False


def test_resource_validators_none_ok_when_not_required():
    flags = {key: None for key in RESOURCE_EXPERIMENT_VALIDATOR_KEYS}
    assert resource_validators_ok(flags, resource_experiment_required=False) is True


def test_resource_validators_none_fails_when_required():
    flags = {key: None for key in RESOURCE_EXPERIMENT_VALIDATOR_KEYS}
    assert resource_validators_ok(flags, resource_experiment_required=True) is False


def test_resource_validators_false_always_fails():
    flags = {key: True for key in RESOURCE_EXPERIMENT_VALIDATOR_KEYS}
    flags["performance_integrity_passed"] = False
    assert resource_validators_ok(flags, resource_experiment_required=False) is False
    assert resource_validators_ok(flags, resource_experiment_required=True) is False


def test_resource_validators_true_passes_when_required():
    flags = {key: True for key in RESOURCE_EXPERIMENT_VALIDATOR_KEYS}
    assert resource_validators_ok(flags, resource_experiment_required=True) is True


def test_core_validators_reject_none():
    flags = {key: True for key in CORE_VALIDATOR_KEYS}
    assert core_validators_ok(flags) is True
    flags["all_checksums_valid"] = None
    assert core_validators_ok(flags) is False
    flags["all_checksums_valid"] = False
    assert core_validators_ok(flags) is False


def test_is_not_false_must_not_be_used_for_required():
    """Document the anti-pattern: ``is not False`` treats None as pass."""
    value = None
    # Anti-pattern (forbidden for required validators):
    assert (value is not False) is True
    # Correct required check:
    assert required_validator_passed(value) is False
