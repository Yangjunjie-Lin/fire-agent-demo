from __future__ import annotations

from copy import deepcopy

import jsonschema
import pytest

from fire_agent_demo.runtime.stages.output.contracts.schema_validation import validate_m3_artifact

from tests.stages.output.conftest import make_context, run_release_assurance_case


def _validate(filename: str, payload: dict) -> None:
    audit = validate_m3_artifact(payload, filename)
    if not audit["valid"]:
        raise jsonschema.ValidationError(",".join(audit["error_codes"]))


def test_all_runtime_artifacts_validate() -> None:
    result = run_release_assurance_case(make_context())
    _validate(
        "structured_briefing.schema.json",
        result["composition"]["structured_briefing"],
    )
    _validate("render_plan.schema.json", result["composition"]["render_plan"])
    _validate(
        "user_visible_response.schema.json",
        result["final"]["user_visible_response"],
    )
    _validate("final_gate_decision.schema.json", result["final"])


@pytest.mark.parametrize(
    ("artifact", "schema_name", "path"),
    [
        ("final", "final_gate_decision.schema.json", []),
        ("final", "final_gate_decision.schema.json", ["authority_validation"]),
        ("composition", "structured_briefing.schema.json", ["structured_briefing", "composition_audit"]),
        ("composition", "render_plan.schema.json", ["render_plan", "render_items", 0]),
    ],
)
def test_unknown_critical_field_is_rejected(
    artifact: str, schema_name: str, path: list
) -> None:
    result = run_release_assurance_case(make_context())
    payload = deepcopy(result[artifact])
    if artifact == "composition":
        payload = payload[path.pop(0)]
    cursor = payload
    for part in path:
        cursor = cursor[part]
    cursor["unknown_security_field"] = True
    with pytest.raises(jsonschema.ValidationError):
        _validate(schema_name, payload)
