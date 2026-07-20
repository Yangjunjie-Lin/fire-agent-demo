import json
from pathlib import Path

import yaml
import pytest
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError
from referencing import Registry, Resource

from fire_agent_demo.runtime.stages.safety.checker.policy import (
    DEFAULT_POLICY_PATH,
    POLICY_SCHEMA_PATH,
    load_policy_bundle,
)
from fire_agent_demo.runtime.stages.safety.checker import run_safety_checker
from fire_agent_demo.shared.paths import REPO_ROOT
from tests.stages.safety.checker.conftest import build_payload


ROOT = REPO_ROOT
SCHEMA_ROOT = ROOT / "schemas" / "runtime" / "safety"


def test_policy_bundle_is_schema_valid_and_versioned() -> None:
    schema = json.loads(POLICY_SCHEMA_PATH.read_text(encoding="utf-8"))
    payload = yaml.safe_load(DEFAULT_POLICY_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(payload)
    bundle = load_policy_bundle()
    assert bundle.bundle_id == "SAFETY_POLICY_M2_V1"
    assert len(bundle.by_id) == 11
    assert "POLICY_RISK_CONFIDENCE_M2" in bundle.by_id
    assert len(bundle.sha256) == 64


def test_decision_and_component_schemas_validate_runtime_output(safe_payload) -> None:
    schemas = {
        path.name: json.loads(path.read_text(encoding="utf-8"))
        for path in SCHEMA_ROOT.glob("*.schema.json")
    }
    registry = Registry().with_resources(
        [
            (schema["$id"], Resource.from_contents(schema))
            for schema in schemas.values()
        ]
    )
    result = run_safety_checker(safe_payload)
    Draft202012Validator(
        schemas["safety_decision.schema.json"], registry=registry
    ).validate(result)
    Draft202012Validator(schemas["action_safety_decision.schema.json"]).validate(
        result["action_decisions"][0]
    )
    Draft202012Validator(schemas["assurance_certificate.schema.json"]).validate(
        result["assurance_certificate"]
    )


def _decision_validator() -> Draft202012Validator:
    schemas = {
        path.name: json.loads(path.read_text(encoding="utf-8"))
        for path in SCHEMA_ROOT.glob("*.schema.json")
    }
    registry = Registry().with_resources(
        [
            (schema["$id"], Resource.from_contents(schema))
            for schema in schemas.values()
        ]
    )
    return Draft202012Validator(
        schemas["safety_decision.schema.json"], registry=registry
    )


def test_unknown_top_level_decision_field_is_rejected(safe_payload) -> None:
    result = run_safety_checker(safe_payload)
    result["force_approved"] = True

    with pytest.raises(ValidationError):
        _decision_validator().validate(result)


def test_unknown_critical_nested_field_is_rejected(safe_payload) -> None:
    result = run_safety_checker(safe_payload)
    result["summary"]["force_approved"] = 1

    with pytest.raises(ValidationError):
        _decision_validator().validate(result)


def test_explicit_extensions_namespace_is_accepted(safe_payload) -> None:
    result = run_safety_checker(safe_payload)
    result["extensions"] = {
        "research_probe": {"non_authoritative": True, "value": 1}
    }

    _decision_validator().validate(result)


@pytest.mark.parametrize(
    "payload",
    [
        {"candidate_actions": [{"action_id": "ACT_LEGACY"}]},
        build_payload(critical=True, requires_confirmation=True),
    ],
)
def test_strict_schema_covers_fail_closed_and_hitl_outputs(payload) -> None:
    _decision_validator().validate(run_safety_checker(payload))


def test_invalid_policy_bundle_fails_closed(tmp_path, safe_payload) -> None:
    invalid = tmp_path / "invalid.yaml"
    invalid.write_text("bundle_id: unsafe\n", encoding="utf-8")
    result = run_safety_checker(safe_payload, policy_path=str(invalid))
    assert result["decision_status"] == "unavailable_fail_closed"
    assert result["approved_candidate_actions"] == []


def test_disabled_required_policy_fails_closed(tmp_path, safe_payload) -> None:
    policy = yaml.safe_load(DEFAULT_POLICY_PATH.read_text(encoding="utf-8"))
    policy["policies"][0]["enabled"] = False
    invalid = tmp_path / "disabled_required_policy.yaml"
    invalid.write_text(yaml.safe_dump(policy, sort_keys=False), encoding="utf-8")

    result = run_safety_checker(safe_payload, policy_path=str(invalid))

    assert result["decision_status"] == "unavailable_fail_closed"
    assert result["approved_candidate_actions"] == []
