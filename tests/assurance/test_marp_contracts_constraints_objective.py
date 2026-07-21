from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from fire_agent_demo.runtime.assurance.contracts.common import ContractValidationError
from fire_agent_demo.runtime.assurance.repair.constraints import MARPConstraintCompiler
from fire_agent_demo.runtime.assurance.repair.contracts import (
    MARPProblem,
    default_cost_config,
)
from fire_agent_demo.runtime.assurance.repair.objective import evaluate_plan_cost
from fire_agent_demo.runtime.assurance.repair.exact_solver import MARPExactSolver
from tests.assurance.repair_fixtures import make_problem


def test_marp_problem_round_trip_and_hash_are_stable():
    problem = make_problem()
    restored = MARPProblem.from_dict(problem.to_dict())
    assert restored == problem
    assert restored.problem_hash == problem.problem_hash
    assert restored.real_world_execution_allowed is False
    assert restored.allow_persist is False


def test_cost_config_rejects_negative_and_hashes_all_fields():
    config = default_cost_config()
    assert len(config.config_hash) == 64
    with pytest.raises(ContractValidationError):
        replace(config, hitl_cost=-1, config_hash="")
    changed = replace(config, hitl_cost=config.hitl_cost + 1, config_hash="")
    assert changed.config_hash != config.config_hash


def test_constraint_compiler_is_explicit_and_rejects_blocked_low_cost_action():
    problem = make_problem()
    compiled = MARPConstraintCompiler().compile(problem)
    kinds = {item.constraint_type for item in compiled.constraints}
    assert {
        "CATALOG_MEMBERSHIP",
        "MANDATORY_ACTION",
        "BLOCKED_ACTION",
        "ORDERING",
        "LOCAL_SCOPE",
        "COMPLETED_IMMUTABILITY",
        "RELEASE_OBLIGATION",
    } <= kinds
    candidate = {
        "ordered_action_ids": ["ACT_A", "ACT_TRAP", "ACT_C"],
        "dependencies": [{"action_id": "ACT_C", "depends_on": ["ACT_TRAP"]}],
    }
    check = MARPConstraintCompiler().check(problem, candidate)
    assert not check.hard_constraints_satisfied
    assert any("BLOCKED_ACTION_SELECTED" in item for item in check.violations)


def test_local_scope_preserves_prefix_and_suffix():
    problem = make_problem()
    candidate = {
        "ordered_action_ids": ["ACT_SAFE", "ACT_A", "ACT_C"],
        "dependencies": [],
    }
    check = MARPConstraintCompiler().check(problem, candidate)
    assert not check.hard_constraints_satisfied
    assert any(item.startswith("SCOPE_EXPANSION") for item in check.violations)


def test_objective_contains_exactly_all_eight_nonnegative_costs():
    problem = make_problem()
    plan = {
        "ordered_action_ids": ["ACT_A", "ACT_SAFE", "ACT_C"],
        "dependencies": [
            {"action_id": "ACT_SAFE", "depends_on": ["ACT_A"]},
            {"action_id": "ACT_C", "depends_on": ["ACT_SAFE"]},
        ],
    }
    cost = evaluate_plan_cost(problem, plan)
    payload = cost.to_dict()
    assert set(payload) == {
        "action_edit_cost",
        "new_action_cost",
        "evidence_cost",
        "state_refresh_cost",
        "hitl_cost",
        "reverification_cost",
        "certificate_loss_cost",
        "residual_risk_cost",
        "total_cost",
    }
    assert payload["total_cost"] == sum(
        value for key, value in payload.items() if key != "total_cost"
    )
    assert all(value >= 0 for value in payload.values())


def test_problem_and_solution_match_frozen_json_schemas():
    schema_root = Path("schemas/marp_v1").resolve()
    problem_schema = json.loads(
        (schema_root / "problem.schema.json").read_text(encoding="utf-8")
    )
    solution_schema = json.loads(
        (schema_root / "solution.schema.json").read_text(encoding="utf-8")
    )
    cost_schema = json.loads(
        (schema_root / "cost_config.schema.json").read_text(encoding="utf-8")
    )
    registry = Registry().with_resource(
        cost_schema["$id"], Resource.from_contents(cost_schema)
    )
    problem = make_problem()
    Draft202012Validator(problem_schema, registry=registry).validate(problem.to_dict())
    Draft202012Validator(solution_schema).validate(
        MARPExactSolver().solve(problem).solution.to_dict()
    )
