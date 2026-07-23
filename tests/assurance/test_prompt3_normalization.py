from __future__ import annotations

from copy import deepcopy

import pytest

from fire_agent_demo.runtime.assurance.adapters import (
    CatalogViolationError,
    InitialAssuranceCompilationService,
    PlanOrderingError,
    compile_plan_version,
    normalize_runtime_result,
)
from tests.assurance.prompt3_fixtures import (
    fixed_clock,
    make_runtime_result,
    make_state_input,
)


def test_complete_runtime_result_normalizes_without_mutation():
    runtime = make_runtime_result()
    before = deepcopy(runtime)
    normalized = normalize_runtime_result(
        runtime, state_input=make_state_input(), clock=fixed_clock
    )
    assert normalized.normalization_status == "COMPLETE"
    assert normalized.normalization_errors == []
    assert normalized.plan_steps[1]["dependency_step_ids"] == [
        normalized.plan_steps[0]["step_id"]
    ]
    assert normalized.__class__.from_dict(normalized.to_dict()) == normalized
    assert runtime == before


def test_unknown_optional_runtime_field_is_ignored_with_warning():
    runtime = make_runtime_result()
    runtime["future_optional_display_field"] = {"text": "not authoritative"}
    normalized = normalize_runtime_result(runtime, clock=fixed_clock)
    assert normalized.normalization_status == "PARTIAL"
    assert (
        "ignored_unknown_runtime_field:future_optional_display_field"
        in normalized.normalization_warnings
    )


def test_malformed_legacy_result_is_invalid():
    normalized = normalize_runtime_result(
        {"created_at": fixed_clock()}, clock=fixed_clock
    )
    assert normalized.normalization_status == "INVALID"
    assert {
        "missing_scene_id",
        "missing_incident_id",
        "missing_selected_plan",
    }.issubset(normalized.normalization_errors)


def test_catalog_external_action_is_invalid_and_cannot_compile():
    runtime = make_runtime_result()
    runtime["escp_result"]["candidate_plans"][0]["ordered_action_ids"].append(
        "ACT_EXTERNAL"
    )
    normalized = normalize_runtime_result(runtime, clock=fixed_clock)
    assert normalized.normalization_status == "INVALID"
    with pytest.raises(CatalogViolationError):
        compile_plan_version(normalized, clock=fixed_clock)


def test_duplicate_action_is_rejected():
    runtime = make_runtime_result()
    runtime["escp_result"]["candidate_plans"][0]["ordered_action_ids"].append(
        "ACT_INSPECT"
    )
    normalized = normalize_runtime_result(runtime, clock=fixed_clock)
    assert "duplicate_action_in_selected_plan" in normalized.normalization_errors
    with pytest.raises(CatalogViolationError):
        compile_plan_version(normalized, clock=fixed_clock)


@pytest.mark.parametrize("kind", ["reverse", "cycle", "missing"])
def test_invalid_plan_ordering_is_rejected(kind):
    runtime = make_runtime_result()
    dependencies = runtime["escp_result"]["candidate_plans"][0]["dependencies"]
    if kind == "reverse":
        dependencies[0]["depends_on"] = ["ACT_INSPECT"]
    elif kind == "cycle":
        dependencies[0]["depends_on"] = ["ACT_INSPECT"]
        dependencies[1]["depends_on"] = ["ACT_PREPARE"]
    else:
        dependencies[1]["depends_on"] = ["ACT_MISSING"]
    normalized = normalize_runtime_result(runtime, clock=fixed_clock)
    assert normalized.normalization_status == "INVALID"
    with pytest.raises(PlanOrderingError):
        compile_plan_version(normalized, clock=fixed_clock)


def test_missing_hitl_is_incomplete_and_rejected_hitl_remains_explicit():
    missing = make_runtime_result()
    missing["hitl_result"] = {}
    assert (
        normalize_runtime_result(missing, clock=fixed_clock).normalization_status
        == "INCOMPLETE"
    )
    rejected = make_runtime_result()
    receipt = rejected["hitl_result"]["hitl_release_receipt"]
    receipt["approved_confirmation_ids"] = []
    receipt["rejected_confirmation_ids"] = ["CONFIRM_INSPECT"]
    assert normalize_runtime_result(rejected, clock=fixed_clock).hitl_receipts[0][
        "rejected_confirmation_ids"
    ] == ["CONFIRM_INSPECT"]


def test_final_gate_deny_is_preserved_during_normalization():
    runtime = make_runtime_result()
    runtime["final_gate_result"]["release_status"] = "blocked_by_safety"
    runtime["final_gate_result"]["action_briefing_released"] = False
    normalized = normalize_runtime_result(runtime, clock=fixed_clock)
    assert normalized.final_gate_result["release_status"] == "blocked_by_safety"
    assert normalized.normalization_status == "COMPLETE"


def test_service_requires_catalog_validity_before_any_persistence(assurance_db):
    runtime = make_runtime_result()
    runtime["escp_result"]["candidate_plans"][0]["ordered_action_ids"].append(
        "ACT_EXTERNAL"
    )
    service = InitialAssuranceCompilationService(assurance_db, clock=fixed_clock)
    with pytest.raises(CatalogViolationError):
        service.compile_and_persist(runtime, state_input=make_state_input())
    assert assurance_db.execute("SELECT COUNT(*) FROM plan_versions").fetchone()[0] == 0
