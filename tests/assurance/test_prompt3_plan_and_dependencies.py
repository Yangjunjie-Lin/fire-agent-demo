from __future__ import annotations

import ast
import inspect
from copy import deepcopy

import pytest

import fire_agent_demo.runtime.assurance.adapters.dependency_adapter as dependency_module
from fire_agent_demo.runtime.assurance.adapters import (
    DependencyCompilationError,
    InitialAssuranceCompilationService,
)
from tests.assurance.prompt3_fixtures import (
    fixed_clock,
    make_runtime_result,
    make_state_input,
)


def _dry_run(assurance_db, runtime=None):
    service = InitialAssuranceCompilationService(assurance_db, clock=fixed_clock)
    return service.compile_and_persist(
        runtime or make_runtime_result(), state_input=make_state_input(), dry_run=True
    )


def test_plan_hash_order_and_parent_lineage_are_deterministic(assurance_db):
    runtime = make_runtime_result()
    first = _dry_run(assurance_db, runtime)
    changed_display = deepcopy(runtime)
    changed_display["agent_output"]["action_catalog"][1]["title"] = (
        "Different display title"
    )
    changed_display["agent_output"]["action_catalog"][1]["rationale_reference"] = (
        "OTHER_TRACE"
    )
    changed_display["escp_result"]["selected_actions"][1]["title"] = (
        "Different display title"
    )
    second = _dry_run(assurance_db, changed_display)
    assert first.plan_version.plan_hash == second.plan_version.plan_hash
    assert first.plan_version.plan_version_id == second.plan_version.plan_version_id
    parented = InitialAssuranceCompilationService(
        assurance_db, clock=fixed_clock
    ).compile_and_persist(
        runtime,
        state_input=make_state_input(),
        parent_plan_version_id="PLANV_PARENT",
        version_number=2,
        dry_run=True,
    )
    assert parented.plan_version.parent_plan_version_id == "PLANV_PARENT"
    assert parented.plan_version.plan_hash != first.plan_version.plan_hash


def test_all_explicit_dependency_categories_compile(assurance_db):
    result = _dry_run(assurance_db)
    counts = {}
    for dependency in result.plan_dependencies:
        counts[dependency.dependency_type] = (
            counts.get(dependency.dependency_type, 0) + 1
        )
    assert set(counts) == {
        "RULE",
        "EVIDENCE",
        "STATE",
        "PRECONDITION",
        "CONFIRMATION",
        "RESOURCE",
        "AUTHORITY",
        "RELEASE_OBLIGATION",
    }
    assert result.dependency_compilation_report.status == "COMPLETE"
    assert (
        result.dependency_compilation_report.__class__.from_dict(
            result.dependency_compilation_report.to_dict()
        )
        == result.dependency_compilation_report
    )
    assert all(
        item.provenance["mapping"] == "explicit_only"
        for item in result.plan_dependencies
    )
    assert any(item.relation_type == "DEPENDS_ON" for item in result.plan_dependencies)
    assert any(item.logical_operator == "AND" for item in result.plan_dependencies)
    assert any(item.logical_operator == "NOT" for item in result.plan_dependencies)


@pytest.mark.parametrize(
    "mutation, expected_status",
    [
        ("missing_support", "INCOMPLETE"),
        ("missing_state", "INCOMPLETE"),
        ("stale_state", "COMPLETE"),
        ("conflicted_state", "COMPLETE"),
        ("unsupported_evidence", "COMPLETE"),
    ],
)
def test_dependency_missing_and_failure_states_are_not_upgraded(
    assurance_db, mutation, expected_status
):
    runtime = make_runtime_result()
    inspect_action = runtime["agent_output"]["action_catalog"][1]
    inspect_proof = runtime["escp_result"]["proof_carrying_supports"][1]
    if mutation == "missing_support":
        runtime["escp_result"]["proof_carrying_supports"] = [
            runtime["escp_result"]["proof_carrying_supports"][0]
        ]
    elif mutation == "missing_state":
        inspect_proof["state_supports"] = []
    elif mutation == "stale_state":
        inspect_proof["state_supports"][0]["record"]["is_stale"] = True
        inspect_proof["state_supports"][0]["valid"] = False
    elif mutation == "conflicted_state":
        inspect_proof["state_supports"][0]["record"]["unresolved_conflict"] = True
    elif mutation == "unsupported_evidence":
        inspect_proof["evidence_supports"][0]["entails"] = False
    result = _dry_run(assurance_db, runtime)
    assert result.dependency_compilation_report.status == expected_status
    if mutation == "stale_state":
        state = next(
            item for item in result.plan_dependencies if item.dependency_type == "STATE"
        )
        assert (state.current_status, state.invalidation_reason) == (
            "INVALID",
            "stale_state",
        )
    if mutation == "conflicted_state":
        assert (
            next(
                item
                for item in result.plan_dependencies
                if item.dependency_type == "STATE"
            ).current_status
            == "CONFLICTED"
        )
    if mutation == "unsupported_evidence":
        assert (
            next(
                item
                for item in result.plan_dependencies
                if item.dependency_source_id == "EVID_INSPECT"
            ).current_status
            == "INVALID"
        )
    assert inspect_action["action_id"] == "ACT_INSPECT"


def test_invalid_dependency_source_id_is_rejected(assurance_db):
    runtime = make_runtime_result()
    runtime["escp_result"]["proof_carrying_supports"][1]["evidence_supports"][0][
        "id"
    ] = ""
    with pytest.raises(DependencyCompilationError):
        _dry_run(assurance_db, runtime)


def test_dependency_compiler_has_no_model_transport():
    tree = ast.parse(inspect.getsource(dependency_module))
    imports = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    } | {
        str(node.module or "")
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
    }
    assert not any(name == "openai" or ".llm" in name for name in imports)
